"""M7 dam / embankment breach: Froehlich peak flow, rating-curve inversion per ~1 km reach, connected cells below
the resulting level (the M6-M8 v2 physics, routing.py and forcing.py copied unchanged)."""
import numpy as np

from validation.methods import forcing, routing

REACH_M = 1000.0
STAGES = np.linspace(0.05, 60.0, 1200)
N_MANNING = 0.05


def froehlich_peak(volume_m3, height_m):
    """Froehlich (1995): Qp = 0.607 V^0.295 Hw^1.24 (m3/s)."""
    return 0.607 * float(volume_m3) ** 0.295 * float(height_m) ** 1.24


def corridor(elev, path, volume_m3, height_m, cell=30.0):
    """Boolean corridor, or None when an input is missing."""
    from scipy.ndimage import distance_transform_edt
    elev = np.asarray(elev, np.float64)
    if len(path) < 2 or not all(np.isfinite(v) and v > 0 for v in (volume_m3, height_m)):
        return None
    Q = froehlich_peak(volume_m3, height_m)
    P = np.array(path)
    step = np.r_[0, np.hypot(*(np.diff(P, axis=0).T))] * cell
    reach = np.floor(np.cumsum(step) / REACH_M).astype(int)
    idx = np.full(elev.shape, -1)
    idx[tuple(P.T)] = np.arange(len(P))
    _, (ri, ci) = distance_transform_edt(idx < 0, return_indices=True)
    near = idx[ri, ci]
    hap = elev - elev[ri, ci]                              # height above the nearest path cell
    gy, gx = np.gradient(elev, cell)
    slope = np.hypot(gx, gy)
    out = np.zeros(elev.shape, bool)
    for k in np.unique(reach):
        cells = P[reach == k]
        length = max(cell, float(step[reach == k].sum()))
        m = np.isin(near, np.flatnonzero(reach == k)) & np.isfinite(hap)
        zb = elev[tuple(cells.T)]
        bed = max(1e-4, (zb[0] - zb[-1]) / length)
        ys, q = forcing.rating(hap[m], np.nan_to_num(slope[m]), cell * cell, length, bed, n=N_MANNING, ys=STAGES)
        y = forcing.stage_for(Q, ys, q)
        z = np.where(m, hap, np.nan)
        L = routing.level_from_sources(z, [tuple(cells.T)], [y])
        out |= np.isfinite(L) & (z < y)
    return out
