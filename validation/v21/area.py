"""
The v2.1 method on a user's area, exactly as it was tested: a 20 km box at 250 m centred on the area (the test's GFD
box), the same features, the same frozen trees and lambda; the area's cells are then ranked. NumPy, SciPy and Earth
Engine only (the hosted runtime). The copy of validation/v2/area.py with M8's snow-melt feature added.

The flood's date is not known for a user's area. CHOICE (as v2): the last complete year (built-up epoch at or before
it), and water history up to the year before it (capped by the JRC record).
CHOICE (v2.1, M8 only, made before the lock): snow-water-equivalent loss is v1's measure (ERA5-Land SWE 14 days
before a date minus SWE on that date, meaned over the upstream basin) at the date of the last complete year's main
melt: among the 14-day windows ending every 7 days from 15 January, the one with the largest mean loss over the
upstream window around the box.
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from validation import grid as G
from validation import inputs as I
from validation import protocol as P1
from validation.v21 import features as F
from validation.v21 import model as Mod

SWE_STEP_DAYS = 7
SWE_SPAN_DAYS = 14


class Missing(RuntimeError):
    """A required input is missing for the area."""


def window_axes(win):
    """Cell-centre longitudes (columns) and latitudes (rows) of an EPSG:4326 window, as 1-D arrays: the values
    validation.grid.cell_lonlat gives for every cell, without the full 2-D arrays."""
    a, _, x0, _, e, y1 = win["transform"]
    H, W = win["shape"]
    return x0 + (np.arange(W) + 0.5) * a, y1 + (np.arange(H) + 0.5) * e


def sample_axes(src_g, a, lon1, lat1, dtype=np.float64):
    """validation.inputs._sample on a full window given by its 1-D axes (dtype float32 only for float32 values)."""
    t = src_g["transform"]
    c = np.floor((lon1 - t[2]) / t[0]).astype(int)
    r = np.floor((lat1 - t[5]) / t[4]).astype(int)
    okc = (c >= 0) & (c < src_g["shape"][1])
    okr = (r >= 0) & (r < src_g["shape"][0])
    out = np.full((len(lat1), len(lon1)), np.nan, dtype)
    out[np.ix_(okr, okc)] = a[np.ix_(r[okr], c[okc])]
    return out


def upstream_mean_at(h, field, lat1, cells, tol=0.01):
    """validation.inputs.upstream_mean(h["d"], h["a"], field, cos(lat)) at the flat cell indices `cells` only: the
    same arithmetic in the same order (float64 sums, the same accumulation order), so the values are identical, with
    compact index types, in-place steps and no full-size output, so the hosted memory limit holds on the 8-degree
    window. `h` (HydroSHEDS d, a) and `field` are one-element-consumed: h["d"] and field[0] are dropped once used.
    Counts (n, bad) are float32, exact for whole numbers below 2**24 (the window has 1920 x 1920 cells)."""
    direction, acc = h.pop("d"), h["a"]
    H, W = direction.shape
    valid = (np.isfinite(acc) & np.isfinite(direction)).ravel()
    d = np.where(np.isfinite(direction), direction, 0).astype(np.int16).ravel()
    del direction
    to = np.full(H * W, -1, np.int32)
    for code, (dr, dc) in I.D8.items():
        src = np.flatnonzero(valid & (d == code))
        r2, c2 = src // W + dr, src % W + dc
        ok = (r2 >= 0) & (r2 < H) & (c2 >= 0) & (c2 < W)
        to[src[ok]] = (r2[ok] * W + c2[ok]).astype(np.int32)
        del src, r2, c2, ok
    del d
    # the accumulation order first (before the four running sums exist): valid cells by accumulation, stable
    a_all = acc.ravel()
    idx = np.flatnonzero(valid).astype(np.int32)
    a = a_all[idx]
    srt = np.argsort(a, kind="stable")
    order = idx[srt]
    del idx
    a = a[srt]
    del srt
    cuts = np.r_[0, np.flatnonzero(np.diff(a)) + 1, len(a)]
    del a
    # only cells that drain into `cells` reach their sums. Mark them, walking the groups from the largest
    # accumulation down (a target has a larger accumulation than its source, so it is decided first); every source
    # of a marked cell is then marked, so the restricted sums are the full ones.
    cells = np.asarray(cells)
    mark = np.zeros(H * W, bool)
    mark[cells] = True
    for s, e in zip(cuts[:-1][::-1], cuts[1:][::-1]):
        k = order[s:e]
        t = to[k]
        ok = t >= 0
        k, t = k[ok], t[ok]
        up = a_all[t] > a_all[k]
        k, t = k[up], t[up]
        mark[k] |= mark[t]
    sel = mark[order]
    kept = np.flatnonzero(sel)
    del sel
    grp = np.searchsorted(cuts, kept, side="right") - 1            # each kept position's group
    order = order[kept]                                            # the same order, restricted
    del kept
    cuts = np.r_[0, np.flatnonzero(np.diff(grp)) + 1, len(order)]
    del grp
    sub = np.flatnonzero(mark).astype(np.int32)
    del mark
    pos = np.full(H * W, -1, np.int32)
    pos[sub] = np.arange(len(sub), dtype=np.int32)
    # the sums on those cells: n, num = nan_to_num(f) * w, den = w, bad, as upstream_mean (f float32 or float64,
    # w = cos(lat) of the cell's row)
    wrow = np.cos(np.radians(np.asarray(lat1, np.float64)))
    f = field.pop().ravel()[sub]
    w = wrow[sub // W]
    vs = valid[sub]
    keep = np.isfinite(f)
    bad = (vs & ~keep).astype(np.float32)
    keep &= vs
    num = np.nan_to_num(f) * w                                     # float64, elementwise as upstream_mean
    num[~keep] = 0.0
    den = np.where(vs, w, 0.0)
    n = vs.astype(np.float32)
    del f, w, keep
    for s, e in zip(cuts[:-1], cuts[1:]):
        k = order[s:e]
        t = to[k]
        ok = t >= 0
        k, t = k[ok], t[ok]
        up = a_all[t] > a_all[k]
        k, t = pos[k[up]], pos[t[up]]
        ok = t >= 0                                                # a box cell draining out of the marked set
        k, t = k[ok], t[ok]
        for x in (n, num, den, bad):
            np.add.at(x, t, x[k])
    pc = pos[cells]
    tot, nn = a_all[cells].astype(np.float64), n[pc].astype(np.float64)
    complete = np.abs(nn - 1 - tot) <= np.maximum(1.0, tol * tot)
    complete |= np.abs(nn - tot) <= np.maximum(1.0, tol * tot)
    dc_ = den[pc]
    return np.where(valid[cells] & complete & (bad[pc] == 0) & (dc_ > 0), num[pc] / np.where(dc_ > 0, dc_, 1),
                    np.nan)



def pixels32(img, g, label, strips=4):
    """validation.inputs.pixels (susceptibility.hydro_rasters.compute_pixels) kept as float32, NaN where no data,
    fetched in `strips` row strips of the same grid (pixel-aligned, so the values are the same) to bound the client's
    transient memory. Earth Engine sends float32 (`toFloat`), so these are the values compute_pixels widens to
    float64."""
    import ee
    from affine import Affine
    from ee_timeout import call
    from susceptibility import hydro_rasters as HR
    HR.ensure_deadline(HR.EE_TIMEOUT_S * 1000)
    a_, b_, x0, d_, e_, y1 = g["transform"]
    H, W = g["shape"]
    expr = img.unmask(HR.NODATA).toFloat()
    out = None
    edges = np.linspace(0, H, strips + 1).round().astype(int)
    for r0, r1 in zip(edges[:-1], edges[1:]):
        tr = Affine(a_, b_, x0, d_, e_, y1 + r0 * e_)
        arr = call(lambda: ee.data.computePixels({"expression": expr, "fileFormat": "NUMPY_NDARRAY",
                                                  "grid": HR.ee_grid(tr, (int(r1 - r0), W), g["crs"])}),
                   timeout=HR.EE_TIMEOUT_S, retries=HR.EE_RETRIES, label=f"{label} rows {r0}-{r1}")
        if out is None:
            out = {k: np.empty((H, W), np.float32) for k in arr.dtype.names}
        for k in arr.dtype.names:
            out[k][r0:r1] = arr[k]
        del arr
    for v in out.values():
        v[v == np.float32(HR.NODATA)] = np.nan
    return out


def swe_loss_area(g, year):
    """(SWE loss on g, the melt date chosen) for a user's area; (None, None) if ERA5-Land or HydroSHEDS is missing.
    The melt date is chosen first; the loss at that date is then read exactly as v1 reads it
    (validation.inputs.swe_loss_upstream: SWE 14 days before minus SWE on the day, subtracted in Earth Engine)."""
    import ee
    win = I._window(g)
    fg = I._field_grid(win, 0.1)
    lon1, lat1 = window_axes(win)
    d0 = dt.date(year, 1, 1)
    days = [d0 + dt.timedelta(days=k) for k in range(0, 366, SWE_STEP_DAYS) if (d0 + dt.timedelta(days=k)).year == year]

    def day(x):
        return ee.ImageCollection(P1.ERA5L).filterDate(x.isoformat(), (x + dt.timedelta(days=1)).isoformat()) \
            .select("snow_depth_water_equivalent")
    c = ee.ImageCollection(P1.ERA5L).select("snow_depth_water_equivalent")
    n = c.filterDate(days[0].isoformat(), (days[-1] + dt.timedelta(days=1)).isoformat()).size().getInfo()
    if n < (days[-1] - days[0]).days + 1:
        return None, None
    sw = I.pixels(ee.Image.cat([day(d).first().rename(f"s{i}") for i, d in enumerate(days)]).toFloat(), fg,
                  "era5 swe year")
    k = SWE_SPAN_DAYS // SWE_STEP_DAYS
    # the mean over the window's cells of each loss, taken on the 0.1-degree grid: each field cell weighs the number
    # of window cells that fall in it (the window's cells sample the field grid by row and column)
    t = fg["transform"]
    cc = np.floor((lon1 - t[2]) / t[0]).astype(int)
    rr = np.floor((lat1 - t[5]) / t[4]).astype(int)
    wc = np.bincount(cc[(cc >= 0) & (cc < fg["shape"][1])], minlength=fg["shape"][1]).astype(np.float64)
    wr = np.bincount(rr[(rr >= 0) & (rr < fg["shape"][0])], minlength=fg["shape"][0]).astype(np.float64)
    wgt = np.outer(wr, wc)
    best, best_v = None, -np.inf
    for i in range(k, len(days)):
        a = sw[f"s{i - k}"] - sw[f"s{i}"]
        ok = np.isfinite(a) & (wgt > 0)
        v = float((a[ok] * wgt[ok]).sum() / wgt[ok].sum()) if ok.any() else np.nan
        if np.isfinite(v) and v > best_v:
            best, best_v = i, v
    del sw
    if best is None:
        return None, None
    melt = days[best]
    return swe_loss_on(g, melt), melt.isoformat()


def swe_loss_on(g, date):
    """validation.inputs.swe_loss_upstream(g, {"began": date}) with the area's memory bounds: ERA5-Land SWE 14 days
    before `date` minus SWE on `date`, subtracted in Earth Engine, meaned over the upstream basin. None if missing."""
    import ee
    win = I._window(g)
    fg = I._field_grid(win, 0.1)
    lon1, lat1 = window_axes(win)

    def day(x):
        return ee.ImageCollection(P1.ERA5L).filterDate(x.isoformat(), (x + dt.timedelta(days=1)).isoformat()) \
            .select("snow_depth_water_equivalent")
    a, b = day(date - dt.timedelta(days=SWE_SPAN_DAYS)), day(date)
    if a.size().getInfo() < 1 or b.size().getInfo() < 1:
        return None
    melt = date
    f = I.pixels(day(melt - dt.timedelta(days=SWE_SPAN_DAYS)).first().subtract(day(melt).first()).rename("f").toFloat(),
                 fg, "era5 swe")["f"]
    field = [sample_axes(fg, f.astype(np.float32), lon1, lat1, np.float32)]     # float32 values: exact
    h = pixels32(ee.Image.cat([ee.Image(P1.HS_DIR).select(0).rename("d"), ee.Image(P1.HS_ACC).select(0).rename("a")])
                 .toFloat(), win, "hydrosheds 15s")
    if not np.isfinite(h["a"]).any():
        return None
    # the box's cells in the window (validation.inputs._sample(win, ., blon, blat)), then the upstream mean there only
    blon, blat = G.cell_lonlat(g)
    t = win["transform"]
    c = np.floor((blon - t[2]) / t[0]).astype(int)
    r = np.floor((blat - t[5]) / t[4]).astype(int)
    inside = (r >= 0) & (r < win["shape"][0]) & (c >= 0) & (c < win["shape"][1])
    out = np.full(np.shape(blon), np.nan)
    out[inside] = upstream_mean_at(h, field, lat1, r[inside] * win["shape"][1] + c[inside])
    return I.ranged(out, "swe_loss_m")


def area_score(ty, bbox, year=None, root=None):
    """(grid, score, scored mask) on the 20 km box around the area. NaN where an input is missing or the cell is
    permanent water."""
    w, s, e, n = bbox
    g = G.box_grid((w + e) / 2, (s + n) / 2, P1.GFD_SIDE_M, P1.GFD_CELL_M)
    year = year or dt.date.today().year - 1
    t = I.terrain(g)
    elev = np.asarray(t["elevation_m"], np.float64)
    j = I.jrc(g)
    keep = np.asarray(t["land"], bool) & np.isfinite(elev) & np.isfinite(j) & (np.nan_to_num(j, nan=100.0) < P1.JRC_PERMANENT_PCT)
    swe = None
    if ty == "snowmelt":
        swe, _ = swe_loss_area(g, year)
        if swe is None or not np.isfinite(swe).any():
            raise Missing("snow water equivalent (ERA5-Land) could not be read for the area's basin")
    f = F.compute_grid(ty, g, year, t["upa_km2"], swe)
    m = Mod.load(ty, root)
    X = np.stack([np.asarray(f[k], np.float64) for k in m["feats"]], -1)
    ok = keep & np.isfinite(X).all(-1)
    if ok.sum() < 2:
        raise Missing("no cell of the box has every input")
    score = np.full(elev.shape, np.nan)
    score[ok] = Mod.score_cells(m, X[ok], elev[ok])
    return g, score, ok
