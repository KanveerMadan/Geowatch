"""
FLOOD_V3_PLAN.md §6 step 2: the v3 methods. NumPy and SciPy for the computation; Earth Engine only to read layers.

- compound_candidate: the average of the z-scores of the components' shipped methods (§3).
- jam_site / ice_candidate: the jam-site score and the fixed ice-jam form z(-elevation) + z(jam-site) (§4).
- volume_spread: water reservoirs, volume-limited spread on the breach path (§5.1).
- tailings_corridor: mine-waste dams, v1's M6 LAHARZ corridor with the released volume (§5.2).

A missing input gives NaN (classification) or None (scenario); nothing is filled.
"""
from __future__ import annotations

import numpy as np

from validation.methods import common, debris_flow_glof, embankment_dam_breach as M7, forcing
from validation.v3 import protocol as P

N8 = common.N8


# ── M9 Compound ────────────────────────────────────────────────────────
def compound_candidate(component_scores):
    """Mean of z(score) over the components (no max, no OR). A cell missing any component is NaN."""
    zs = [common.z(np.asarray(s, np.float64)) for s in component_scores]
    if not zs:
        raise ValueError("no component")
    return np.mean(np.stack(zs), axis=0)


# ── M8 Ice jam ─────────────────────────────────────────────────────────
def downstream_index(upa):
    """For each cell, the flat index of its 8-neighbour with the largest upstream area above its own; -1 if none."""
    a = np.where(np.isfinite(upa), upa, -np.inf)
    H, W = a.shape
    pad = np.pad(a, 1, constant_values=-np.inf)
    best = a.copy()
    out = np.full(a.shape, -1, np.int64)
    rr, cc = np.mgrid[0:H, 0:W]
    for dr, dc in N8:
        nb = pad[1 + dr:1 + dr + H, 1 + dc:1 + dc + W]
        take = nb > best
        best = np.where(take, nb, best)
        out = np.where(take, (rr + dr) * W + (cc + dc), out)
    return out


def jam_site(upa, wth, cell_m):
    """Jam-site score per cell (FLOOD_V3_PLAN.md §4, protocol CHOICEs). upa: MERIT upstream area (km2), wth: MERIT
    river width (m), both on one square grid of cell_m. Returns (score, channel mask)."""
    upa = np.asarray(upa, np.float64)
    wth = np.asarray(wth, np.float64)
    H, W = upa.shape
    ch = np.isfinite(upa) & (upa >= P.CHANNEL_KM2)
    dn = downstream_index(np.where(ch, upa, np.nan)).ravel()     # non-channel neighbours are -inf, never taken
    flat_ch = ch.ravel()
    dn = np.where(flat_ch, dn, -1)
    # upstream: the inflowing channel cell with the largest upstream area
    up = np.full(H * W, -1, np.int64)
    upbest = np.full(H * W, -np.inf)
    fu = upa.ravel()
    for i in np.flatnonzero(dn >= 0):
        j = dn[i]
        if fu[i] > upbest[j]:
            upbest[j], up[j] = fu[i], i
    rr, cc = np.divmod(np.arange(H * W), W)

    def walk(i, nxt, dist):
        d, k = 0.0, i
        while d < dist:
            j = nxt[k]
            if j < 0:
                return None
            d += cell_m * np.hypot(rr[j] - rr[k], cc[j] - cc[k])
            k = j
        return k
    site = np.zeros(H * W)
    fw = wth.ravel()
    for i in np.flatnonzero(flat_ch):
        a, b = walk(i, up, P.BEND_ARM_M), walk(i, dn, P.BEND_ARM_M)
        bend = 0.0
        if a is not None and b is not None:
            v1 = np.array([rr[i] - rr[a], cc[i] - cc[a]], float)
            v2 = np.array([rr[b] - rr[i], cc[b] - cc[i]], float)
            c = v1 @ v2 / (np.linalg.norm(v1) * np.linalg.norm(v2))
            bend = float(np.arccos(np.clip(c, -1, 1)) / np.pi)
        narrow = 0.0
        if b is not None and np.isfinite(fw[i]) and np.isfinite(fw[b]) and fw[i] > 0 and fw[b] > 0:
            narrow = max(0.0, 1.0 - fw[b] / fw[i])
        site[i] = max(bend, narrow)
    jam = np.zeros(H * W)
    for i in np.flatnonzero(flat_ch):          # the largest site value within 5 km downstream (the cell included)
        d, k, m = 0.0, i, site[i]
        while True:
            j = dn[k]
            if j < 0:
                break
            d += cell_m * np.hypot(rr[j] - rr[k], cc[j] - cc[k])
            if d > P.JAM_DOWNSTREAM_M:
                break
            m = max(m, site[j])
            k = j
        jam[i] = m
    from scipy.ndimage import distance_transform_edt
    if not ch.any():
        return np.zeros((H, W)), ch
    dist, (ri, ci) = distance_transform_edt(~ch, return_indices=True)
    score = np.where(dist * cell_m <= P.JAM_NEAR_M, jam.reshape(H, W)[ri, ci], 0.0)
    return score, ch


def jam_grid(g):
    """The fine grid nested in scoring grid g (cell / JAM_FINE) plus the margin. Returns (grid, factor, margin)."""
    a, _, x0, _, e, y1 = g["transform"]
    k = P.JAM_FINE
    f = a / k
    m = int(np.ceil(P.JAM_MARGIN_M / f))
    H, W = g["shape"]
    return {"crs": g["crs"], "transform": [f, 0.0, x0 - m * f, 0.0, -f, y1 + m * f],
            "shape": [H * k + 2 * m, W * k + 2 * m]}, k, m


def jam_on_grid(g):
    """Jam-site score on scoring grid g (Earth Engine read of MERIT upa and wth). NaN everywhere if the read fails."""
    import ee
    from validation import inputs as I
    from validation import protocol as P1
    fg, k, m = jam_grid(g)
    mer = ee.Image(P1.MERIT)
    a = I.pixels(ee.Image.cat([mer.select("upa").rename("upa"), mer.select("wth").rename("wth")]).toFloat(), fg,
                 "v3 merit upa+wth")
    upa = I.ranged(a["upa"], "upa_km2")
    wth = np.asarray(a["wth"], np.float64)
    if not np.isfinite(upa).any():
        return np.full(tuple(g["shape"]), np.nan)
    s, _ = jam_site(upa, wth, fg["transform"][0])
    H, W = g["shape"]
    c = k // 2
    return s[m + c:m + H * k:k, m + c:m + W * k:k][:H, :W]


def ice_candidate(elevation, jam):
    """Fixed form: z(-elevation) + z(jam-site score), over cells where both are finite."""
    e = np.asarray(elevation, np.float64)
    j = np.asarray(jam, np.float64)
    ok = np.isfinite(e) & np.isfinite(j)
    out = np.full(e.shape, np.nan)
    if ok.any():
        out[ok] = common.z(-e[ok]) + common.z(j[ok])
    return out


# ── M7 Dam breach ──────────────────────────────────────────────────────
def reach_stages(elev, path, volume_m3, height_m, cell=P.SCENARIO_CELL_M):
    """v1's physics, unchanged (methods/embankment_dam_breach.corridor): Froehlich peak flow and the rating-curve
    inversion per ~1 km reach. Returns (hap, stage per cell, along-path distance of the nearest path cell), or None."""
    from scipy.ndimage import distance_transform_edt
    elev = np.asarray(elev, np.float64)
    if len(path) < 2 or not all(np.isfinite(v) and v > 0 for v in (volume_m3, height_m)):
        return None
    Q = M7.froehlich_peak(volume_m3, height_m)
    Pa = np.array(path)
    step = np.r_[0, np.hypot(*(np.diff(Pa, axis=0).T))] * cell
    along = np.cumsum(step)
    reach = np.floor(along / M7.REACH_M).astype(int)
    idx = np.full(elev.shape, -1)
    idx[tuple(Pa.T)] = np.arange(len(Pa))
    _, (ri, ci) = distance_transform_edt(idx < 0, return_indices=True)
    near = idx[ri, ci]
    hap = elev - elev[ri, ci]
    gy, gx = np.gradient(elev, cell)
    slope = np.hypot(gx, gy)
    stage = np.full(elev.shape, np.nan)
    for k in np.unique(reach):
        cells = Pa[reach == k]
        length = max(cell, float(step[reach == k].sum()))
        mk = np.isin(near, np.flatnonzero(reach == k)) & np.isfinite(hap)
        zb = elev[tuple(cells.T)]
        bed = max(1e-4, (zb[0] - zb[-1]) / length)
        ys, q = forcing.rating(hap[mk], np.nan_to_num(slope[mk]), cell * cell, length, bed, n=M7.N_MANNING,
                               ys=M7.STAGES)
        stage[mk] = forcing.stage_for(Q, ys, q)
    return hap, stage, along[near]


def volume_spread(elev, path, volume_m3, height_m, cell=P.SCENARIO_CELL_M):
    """Water reservoirs (§5.1): cells below their reach's stage, added in rising height above the breach path (ties:
    nearer the breach first), each holding cell area x (stage - height), until they hold the released volume."""
    r = reach_stages(elev, path, volume_m3, height_m, cell)
    if r is None:
        return None
    hap, stage, along = r
    with np.errstate(invalid="ignore"):
        can = np.isfinite(hap) & np.isfinite(stage) & (hap < stage)
    idx = np.flatnonzero(can.ravel())
    h, a = hap.ravel()[idx], along.ravel()[idx]
    order = idx[np.lexsort((a, h))]
    hold = cell * cell * (stage.ravel()[order] - hap.ravel()[order])
    n = int(np.searchsorted(np.cumsum(hold), volume_m3) + 1)
    out = np.zeros(elev.size, bool)
    out[order[:n]] = True
    return out.reshape(np.shape(elev))


def tailings_corridor(elev, path, volume_m3):
    """Mine-waste dams (§5.2): v1's M6 LAHARZ corridor (C = 0.05) on the breach path, with the released volume."""
    s = debris_flow_glof.laharz_on_path(elev, path, volume_m3)
    return None if s is None else np.nan_to_num(s, nan=-1.0) > 0
