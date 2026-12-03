"""
Input layers for one event box, all dated before or during the event, none of them a label.

Every layer is NaN where the source has no data or the value is physically impossible. Nothing is filled.
Grids are validation.grid boxes: {crs, transform, shape}.
"""
from __future__ import annotations

import datetime as dt
import os
import zipfile

import numpy as np

from validation import grid as G
from validation import protocol as P

RANGE = {"elevation_m": (-450.0, 9000.0), "hand_m": (-100.0, 9000.0), "upa_km2": (0.0, 1e8),
         "rain72_mm": (0.0, 3000.0), "rain3h_mm_h": (0.0, 500.0), "swe_loss_m": (-20.0, 20.0),
         "sink_depth_m": (0.0, 2000.0), "jrc_pct": (0.0, 100.0), "built_share": (0.0, 1.0)}


def ranged(a, name):
    lo, hi = RANGE[name]
    a = np.asarray(a, np.float64)
    with np.errstate(invalid="ignore"):
        return np.where(np.isfinite(a) & (a >= lo) & (a <= hi), a, np.nan)


def pixels(img, g, label):
    from affine import Affine
    from susceptibility.hydro_rasters import compute_pixels
    return compute_pixels(img, Affine(*g["transform"]), tuple(g["shape"]), g["crs"], label)


def _mean(img, g, native_m):
    """Area mean of a finer image on the grid (plain sampling when the cells are no coarser than the image)."""
    import ee
    cell = g["transform"][0]
    if cell <= native_m * 1.5:
        return img
    return img.reduceResolution(ee.Reducer.mean(), bestEffort=True, maxPixels=1024)


def fabdem():
    import ee
    c = ee.ImageCollection(P.FABDEM)
    return c.mosaic().setDefaultProjection(c.first().projection())


def terrain(g) -> dict:
    """FABDEM elevation, MERIT Hydro HAND and upstream area, and the land mask (MERIT elevation exists)."""
    import ee
    m = ee.Image(P.MERIT)
    cell = g["transform"][0]
    upa = m.select("upa")
    if cell > 135:
        upa = upa.reduceResolution(ee.Reducer.max(), bestEffort=True, maxPixels=1024)
    a = pixels(ee.Image.cat([_mean(fabdem().select(0), g, 30).rename("elevation_m"),
                             _mean(m.select("hnd"), g, 90).rename("hand_m"), upa.rename("upa_km2"),
                             m.select("elv").mask().rename("land")]).toFloat(), g, "terrain")
    out = {k: ranged(a[k], k) for k in ("elevation_m", "hand_m", "upa_km2")}
    land = np.nan_to_num(a["land"], nan=0.0) > 0
    out["land"] = land
    for k in ("elevation_m", "hand_m", "upa_km2"):
        out[k] = np.where(land, out[k], np.nan)
    return out


def jrc(g):
    """JRC surface water occurrence, % (no record = never water = 0)."""
    import ee
    return ranged(pixels(ee.Image(P.JRC).select("occurrence").unmask(0).rename("o").toFloat(), g, "jrc")["o"], "jrc_pct")


def built_share(g, year: int):
    """Share of the box's cells that are built, Dynamic World, the event year's most common class."""
    import ee
    b = G.lonlat_bounds(g)
    c = ee.ImageCollection(P.DW).filterDate(f"{year}-01-01", f"{year + 1}-01-01") \
        .filterBounds(ee.Geometry.Rectangle(b)).select("label")
    v = pixels(c.mode().eq(6).rename("b").toFloat(), g, "dw")["b"]
    ok = np.isfinite(v)
    return float(v[ok].mean()) if ok.mean() > 0.5 else None


def event_window(e):
    """[start, end) of the event's rain. GFD: its mapped dates. EMS: the 72 h ending at the end of the event day."""
    b = dt.date.fromisoformat(e["began"])
    if e["source"] == "GFD v1":
        return b, dt.date.fromisoformat(e["ended"]) + dt.timedelta(days=1)
    return b - dt.timedelta(days=2), b + dt.timedelta(days=1)


def rain72(g, e):
    """IMERG total over the 72 h event window, mm."""
    import ee
    a, b = event_window(e)
    c = ee.ImageCollection(P.IMERG).filterDate(a.isoformat(), b.isoformat()).select("precipitation")
    n = c.size().getInfo()
    want = 48 * (b - a).days
    if n < want:
        return None
    return ranged(pixels(c.sum().multiply(0.5).rename("r").toFloat(), g, "imerg72")["r"], "rain72_mm")


# ── upstream means on the HydroSHEDS 15" drainage network ───────────────
D8 = {1: (0, 1), 2: (1, 1), 4: (1, 0), 8: (1, -1), 16: (0, -1), 32: (-1, -1), 64: (-1, 0), 128: (-1, 1)}


def upstream_mean(direction, acc, field, weight, tol=0.01):
    """Weighted mean of `field` over each cell's upstream cells (itself included), following D8 directions.
    NaN where a cell's catchment leaves the window (its count disagrees with the global accumulation) or where
    any upstream field value is missing."""
    H, W = direction.shape
    d = np.where(np.isfinite(direction), direction, 0).astype(int)
    valid = np.isfinite(acc) & np.isfinite(direction)
    to = np.full(H * W, -1)
    rr, cc = np.mgrid[:H, :W]
    for code, (dr, dc) in D8.items():
        m = valid & (d == code)
        r2, c2 = rr[m] + dr, cc[m] + dc
        ok = (r2 >= 0) & (r2 < H) & (c2 >= 0) & (c2 < W)
        src = np.flatnonzero(m.ravel())[ok]
        to[src] = r2[ok] * W + c2[ok]
    n = valid.ravel().astype(np.float64)
    f = np.asarray(field, np.float64).ravel()
    w = np.asarray(weight, np.float64).ravel()
    bad = (valid.ravel() & ~np.isfinite(f)).astype(np.float64)
    num = np.where(np.isfinite(f) & valid.ravel(), np.nan_to_num(f) * w, 0.0)
    den = np.where(valid.ravel(), w, 0.0)
    # accumulation strictly grows downstream, so equal-accumulation cells never feed one another
    idx = np.flatnonzero(valid.ravel())
    a = acc.ravel()[idx]
    order = idx[np.argsort(a, kind="stable")]
    a = np.sort(a, kind="stable")
    cuts = np.r_[0, np.flatnonzero(np.diff(a)) + 1, len(a)]
    for s, e in zip(cuts[:-1], cuts[1:]):
        k = order[s:e]
        t = to[k]
        ok = (t >= 0)
        k, t = k[ok], t[ok]
        # a cell whose target does not have a larger accumulation is a data error or a sink: stop there
        up = acc.ravel()[t] > acc.ravel()[k]
        k, t = k[up], t[up]
        for x in (n, num, den, bad):
            np.add.at(x, t, x[k])
    total = acc.ravel()
    complete = np.abs(n - 1 - total) <= np.maximum(1.0, tol * total)
    complete |= np.abs(n - total) <= np.maximum(1.0, tol * total)
    out = np.where(valid.ravel() & complete & (bad == 0) & (den > 0), num / np.where(den > 0, den, 1), np.nan)
    return out.reshape(H, W)


HALF_DEG = 4.0
PX = 1 / 240


def _window(g):
    w, s, e, n = G.lonlat_bounds(g)
    cx, cy = (w + e) / 2, (s + n) / 2
    x0 = np.floor((cx - HALF_DEG) / PX) * PX
    y1 = np.ceil((cy + HALF_DEG) / PX) * PX
    N = int(round(2 * HALF_DEG / PX))
    return {"crs": "EPSG:4326", "transform": [PX, 0.0, float(x0), 0.0, -PX, float(y1)], "shape": [N, N]}


def _field_grid(win, deg):
    x0, y1 = win["transform"][2], win["transform"][5]
    X0, Y1 = np.floor(x0 / deg) * deg, np.ceil(y1 / deg) * deg
    n = int(round(2 * HALF_DEG / deg)) + 2
    return {"crs": "EPSG:4326", "transform": [deg, 0.0, float(X0), 0.0, -deg, float(Y1)], "shape": [n, n]}


def _sample(src_g, a, lon, lat):
    t = src_g["transform"]
    c = np.floor((lon - t[2]) / t[0]).astype(int)
    r = np.floor((lat - t[5]) / t[4]).astype(int)
    ok = (r >= 0) & (r < src_g["shape"][0]) & (c >= 0) & (c < src_g["shape"][1])
    out = np.full(np.shape(lon), np.nan)
    out[ok] = a[r[ok], c[ok]]
    return out


def upstream_on_box(g, img, deg, label):
    """Upstream-catchment mean of an Earth Engine image (its native grid `deg`) for every cell of the box."""
    import ee
    win = _window(g)
    h = pixels(ee.Image.cat([ee.Image(P.HS_DIR).select(0).rename("d"), ee.Image(P.HS_ACC).select(0).rename("a")])
               .toFloat(), win, "hydrosheds 15s")
    if not np.isfinite(h["a"]).any():
        return None
    fg = _field_grid(win, deg)
    f = pixels(img.rename("f").toFloat(), fg, label)["f"]
    lon, lat = G.cell_lonlat(win)
    field = _sample(fg, f, lon, lat)
    um = upstream_mean(h["d"], h["a"], field, np.cos(np.radians(lat)))
    blon, blat = G.cell_lonlat(g)
    return _sample(win, um, blon, blat)


def rain3h_upstream(g, e):
    """Maximum 3 h IMERG intensity (fixed 00, 03, ... UTC blocks) in the event window, mm/h, meaned over the
    upstream catchment."""
    import ee
    a, b = event_window(e)
    c = ee.ImageCollection(P.IMERG).filterDate(a.isoformat(), b.isoformat()).select("precipitation")
    if c.size().getInfo() < 48 * (b - a).days:
        return None
    t0 = ee.Date(a.isoformat())

    def block(k):
        s = t0.advance(ee.Number(k).multiply(3), "hour")
        return c.filterDate(s, s.advance(3, "hour")).mean()
    mx = ee.ImageCollection(ee.List.sequence(0, (b - a).days * 8 - 1).map(block)).max()
    v = upstream_on_box(g, mx, 0.1, "imerg 3h")
    return None if v is None else ranged(v, "rain3h_mm_h")


def swe_loss_upstream(g, e):
    """ERA5-Land snow water equivalent 14 days before the event minus that on the day it began (m), meaned over
    the upstream basin."""
    import ee
    d = dt.date.fromisoformat(e["began"])

    def day(x):
        c = ee.ImageCollection(P.ERA5L).filterDate(x.isoformat(), (x + dt.timedelta(days=1)).isoformat())
        return c.select("snow_depth_water_equivalent")
    a, b = day(d - dt.timedelta(days=14)), day(d)
    if a.size().getInfo() < 1 or b.size().getInfo() < 1:
        return None
    v = upstream_on_box(g, a.first().subtract(b.first()), 0.1, "era5 swe")
    return None if v is None else ranged(v, "swe_loss_m")


# ── sea level (GTSM, ERA5-forced; Copernicus CDS) ───────────────────────
GTSM_DIR = os.path.join(P.CACHE, "gtsm")
GTSM_SET = "sis-water-level-change-timeseries-cmip6"


def gtsm_month(y, m):
    """Path of the month's daily-maximum total water level (global points)."""
    p = os.path.join(GTSM_DIR, f"{y}_{m:02d}")
    nc = [f for f in (os.listdir(p) if os.path.isdir(p) else []) if f.endswith(".nc")]
    if not nc:
        import cdsapi
        os.makedirs(p, exist_ok=True)
        z = os.path.join(p, "dl.zip")
        cdsapi.Client(quiet=True, progress=False).retrieve(GTSM_SET, {
            "variable": ["total_water_level"], "experiment": ["reanalysis"],
            "temporal_aggregation": ["daily_maximum"], "year": [str(y)], "month": [f"{m:02d}"],
            "version": ["v3"]}, z)
        if zipfile.is_zipfile(z):
            with zipfile.ZipFile(z) as f:
                for n in f.namelist():
                    if n.endswith(".nc") and os.path.basename(n):
                        open(os.path.join(p, os.path.basename(n)), "wb").write(f.read(n))
            os.remove(z)
        else:
            os.replace(z, os.path.join(p, "d.nc"))
        nc = [f for f in os.listdir(p) if f.endswith(".nc")]
    return os.path.join(p, nc[0])


GTSM_SCALE, GTSM_FILL = 0.001, -999       # every variable of these files


def _nc(path, var):
    """One variable of a GTSM file as float64 (scale applied, fill -> NaN). Read with GDAL's HDF5 driver: its
    netCDF driver takes the station longitudes for a raster axis and shifts them by 0.36 degrees."""
    import warnings

    import rasterio
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with rasterio.open(f'HDF5:"{path}"://{var}') as d:
            a = d.read(1).astype(np.float64)
            tag = {k.split("#")[-1].split("_")[-1]: v for k, v in (d.tags() | d.tags(1)).items() if var in k}
    if tag and not any("0.001" in str(v) for v in tag.values()):
        raise ValueError(f"GTSM {var}: unexpected scale {tag}")
    a[a == GTSM_FILL] = np.nan
    return a * GTSM_SCALE


def event_water_level(lon, lat, e):
    """(level m, distance km, point) at the nearest GTSM output point: the maximum daily maximum over the event."""
    a = dt.date.fromisoformat(e["began"])
    b = dt.date.fromisoformat(e["ended"])
    best, pt = None, None
    days = [a + dt.timedelta(days=k) for k in range((b - a).days + 1)]
    for y, m in sorted({(d.year, d.month) for d in days}):
        p = gtsm_month(y, m)
        x, yy = _nc(p, "station_x_coordinate").ravel(), _nc(p, "station_y_coordinate").ravel()
        if pt is None:
            km = 111.32 * np.hypot(((x - lon + 180) % 360 - 180) * np.cos(np.radians(lat)), yy - lat)
            i = int(np.nanargmin(km))
            pt = (float(x[i]), float(yy[i]), float(km[i]))
        i = int(np.nanargmin(np.hypot(x - pt[0], yy - pt[1])))
        w = _nc(p, "waterlevel")
        n_days = ((dt.date(y + (m == 12), m % 12 + 1, 1)) - dt.date(y, m, 1)).days
        if w.shape != (n_days, x.size):
            raise ValueError(f"GTSM {y}-{m:02d}: shape {w.shape}")
        q = w[[d.day - 1 for d in days if (d.year, d.month) == (y, m)], i]
        if np.isfinite(q).any():
            best = max(best if best is not None else -np.inf, float(np.nanmax(q)))
    if best is None or not (-10.0 < best < 20.0):
        return None
    return {"level_m": best, "km": pt[2], "lon": pt[0], "lat": pt[1]}
