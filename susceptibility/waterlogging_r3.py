"""
M3 waterlogging as it was validated (results/waterlogging.json): the frozen round-3 model `anc_elev_lgbm_wl`
(lambda 1.0) on round 3's inputs, for the 8 km box centred on an area.

The inputs are round 3's own (experiments flood_learned/fetch.py, features.py, flood_round2/features_r2.py and
flood_round3/wl_feats.py at 9e371a8), kept to the 44 the model reads. The date-dependent ones use the end of the
area's wettest 3 days in the last 20 full years (IMERG) that fall in the Sentinel-2 era: the model reads Sentinel-2 in
the year before, and its record was scored on each flood's own date, not the wettest days on record. Rule 4 of FLOOD_FINAL_PLAN.md: a look-up that fails or a
feature with no value anywhere raises `Missing`; nothing is filled, and "no canals" is only ever read from a
successful look-up.

The model is evaluated here without scikit-learn or LightGBM: `data/flood/m3_model.npz` holds the trees and the
anchor's two coefficients read from validation/frozen/ (tests/test_flood_area.py checks that both give the same
scores).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import heapq
import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(ROOT, "data", "flood", "m3_model.npz")
FROZEN_SHA = "4e3f87381f725e4ac0b4d2a1067d81e72c97984693c478f87cd3a0a0b60e29a5"
SIDE_M, PIXEL_M = 8000.0, 30.0
MARGIN = math.ceil(2000.0 / PIXEL_M)
YEARS = 20
S2_FROM = 2016                  # the first year whose year before has Sentinel-2 images (from June 2015)
N8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
# NaN is the model's own encoding in these, not missing data: no sea inland, never water in the JRC record.
STRUCTURAL = ("sea_spill_m", "shield_depth_m", "sea_conn_1m", "sea_conn_2m", "sea_conn_3m", "jrc_recurrence")
WATER_CLAUSES = {
    "waterway_lines": 'way["waterway"~"^(river|stream|canal|drain|ditch|tidal_channel)$"]',
    "riverbank": 'way["waterway"="riverbank"]',
    "water_ways": 'way["natural"="water"]',
    "water_relations": 'relation["natural"="water"]',
}
CANAL_CLAUSE = 'way["waterway"~"^(drain|ditch|canal)$"]'
WC_CLASSES = {"tree": 10, "shrub": 20, "grass": 30, "crop": 40, "built": 50, "bare": 60, "wetland": 90, "mangrove": 95}
WORLDCOVER = {2020: "ESA/WorldCover/v100", 2021: "ESA/WorldCover/v200"}


class Missing(RuntimeError):
    """A required input is missing: the area has no score."""


# ── the model ───────────────────────────────────────────────────────────
def load_model(path=MODEL) -> dict:
    z = np.load(path, allow_pickle=False)
    m = {k: z[k] for k in z.files}
    if str(m["frozen_sha256"]) != FROZEN_SHA:
        raise RuntimeError("data/flood/m3_model.npz is not from the frozen model")
    m["feats"] = [str(f) for f in m["feats"]]
    return m


def trees_raw(m: dict, D: np.ndarray) -> np.ndarray:
    """LightGBM's raw score (sum of leaf values) for rows D, its missing-value rules included."""
    n = len(D)
    out = np.zeros(n)
    for a, b, la in zip(m["node_start"][:-1], m["node_start"][1:], m["leaf_start"][:-1]):
        if a == b:                                             # a single-leaf tree
            out += m["leaf"][la]
            continue
        node = np.zeros(n, np.int64)
        live = np.arange(n)
        while len(live):
            k = a + node[live]
            x = D[live, m["feat"][k]]
            dec = m["dec"][k]
            miss = (dec >> 2) & 3
            nan = np.isnan(x)
            x0 = np.where(nan & (miss != 2), 0.0, x)
            default = ((miss == 1) & (np.abs(x0) <= 1e-35)) | ((miss == 2) & nan)
            with np.errstate(invalid="ignore"):
                left = np.where(default, (dec & 2) > 0, x0 <= m["thr"][k])
            nxt = np.where(left, m["left"][k], m["right"][k])
            node[live] = nxt
            done = nxt < 0
            out[live[done]] += m["leaf"][la + ~nxt[done]]
            live = live[~done]
    return out


def pct_within(v):
    """Average ranks, 0 to 1 (scipy.stats.rankdata, without its 75 MB import)."""
    v = np.asarray(v, np.float64)
    out = np.full(v.shape, np.nan)
    ok = np.isfinite(v)
    if ok.sum() > 1:
        _, inv, n = np.unique(v[ok], return_inverse=True, return_counts=True)
        out[ok] = ((np.cumsum(n) - (n - 1) / 2)[inv] - 1) / (ok.sum() - 1)
    return out


def score(cols: dict, model: dict) -> np.ndarray:
    """validation.methods.waterlogging.candidate on a {feature: cells} table."""
    v = [np.asarray(cols[f]).ravel() for f in model["feats"]]
    need = [k for k, f in enumerate(model["feats"]) if f not in STRUCTURAL]
    gone = [model["feats"][k] for k in need if not np.isfinite(v[k]).any()]
    if gone:
        raise Missing(f"input not available here: {', '.join(gone)}")
    elev = np.asarray(cols["elev_glo30"], np.float64).ravel()
    ok = np.isfinite(elev)
    for k in need:
        ok &= np.isfinite(v[k])
    a = np.nan_to_num(pct_within(-elev), nan=0.5)
    base = a * float(model["coef"]) + float(model["intercept"])
    f = np.empty(len(elev))
    for i in range(0, len(f), 8192):                           # in parts: the hosted server has 512 MB
        f[i:i + 8192] = trees_raw(model, np.stack([np.asarray(q[i:i + 8192], np.float64) for q in v], axis=1))
    return np.where(ok, np.float32(base + float(model["lambda"]) * f), np.nan)


# ── terrain (flood_learned/features.py, flood_round2/features_r2.py) ─────
def _nan_mean(z, size):
    from scipy.ndimage import uniform_filter
    ok = np.isfinite(z)
    s = uniform_filter(np.where(ok, z, 0.0), size, mode="constant")
    n = uniform_filter(ok.astype(float), size, mode="constant")
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, s / n, np.nan)


def _nan_min(z, size):
    from scipy.ndimage import minimum_filter
    m = minimum_filter(np.where(np.isfinite(z), z, np.inf), size, mode="constant", cval=np.inf)
    return np.where(np.isfinite(m), m, np.nan)


def _slope(z):
    gy, gx = np.gradient(z, PIXEL_M)
    return np.degrees(np.arctan(np.hypot(gx, gy)))


def _laplacian(z):
    out = np.full(z.shape, np.nan)
    out[1:-1, 1:-1] = (z[:-2, 1:-1] + z[2:, 1:-1] + z[1:-1, :-2] + z[1:-1, 2:] - 4 * z[1:-1, 1:-1]) / PIXEL_M ** 2
    return out


def _above(z, src):
    from scipy.ndimage import distance_transform_edt
    src = np.asarray(src, bool) & np.isfinite(z)
    if not src.any():
        return np.full(z.shape, np.nan)
    _, (ri, ci) = distance_transform_edt(~src, return_indices=True)
    return z - z[ri, ci]


def _fill(z, seeds):
    H, W = z.shape
    zz = np.where(np.isfinite(z), z, np.inf).ravel()
    out = np.full(zz.size, np.inf)
    # one flat index per queue entry, not (row, column): the same pop order, a fraction of the memory
    pq = [(float(zz[i]), int(i)) for i in np.flatnonzero((seeds & np.isfinite(z)).ravel())]
    out[[i for _, i in pq]] = [v for v, _ in pq]
    heapq.heapify(pq)
    while pq:
        lev, i = heapq.heappop(pq)
        if lev > out[i]:
            continue
        r, c = divmod(i, W)
        for dr, dc in N8:
            rr, cc = r + dr, c + dc
            if 0 <= rr < H and 0 <= cc < W:
                j = rr * W + cc
                if zz[j] < np.inf:
                    nl = max(float(zz[j]), lev)
                    if nl < out[j]:
                        out[j] = nl
                        heapq.heappush(pq, (nl, j))
    out[~np.isfinite(out)] = np.nan
    return out.reshape(H, W)


def _d8(z):
    H, W = z.shape
    edge = np.zeros(z.shape, bool)
    edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
    filled = _fill(z, edge)
    zf = np.where(np.isfinite(filled), filled, np.inf)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(np.where(np.isfinite(z), z, np.nanmean(z)), PIXEL_M))))
    tan_s = np.tan(np.radians(slope))
    best = np.full(z.shape, -1, int)
    drop = np.zeros(z.shape)
    for k, (dr, dc) in enumerate(N8):
        dist = PIXEL_M * (1.4142 if dr and dc else 1.0)
        sh = np.full(z.shape, np.inf)
        rs, re = max(0, -dr), H - max(0, dr)
        cs, ce = max(0, -dc), W - max(0, dc)
        sh[rs:re, cs:ce] = zf[rs + dr:re + dr, cs + dc:ce + dc]
        with np.errstate(invalid="ignore"):
            d = (zf - sh) / dist
            better = d > drop
        drop[better] = d[better]
        best[better] = k
    acc = np.ones(z.size)
    sacc = tan_s.ravel().copy()
    b = best.ravel()
    for i in np.argsort(-zf, axis=None, kind="stable"):
        k = b[i]
        if k < 0:
            continue
        r, c = divmod(i, W)
        j = (r + N8[k][0]) * W + (c + N8[k][1])
        acc[j] += acc[i]
        sacc[j] += sacc[i]
    return acc.reshape(z.shape), (sacc / acc).reshape(z.shape), tan_s


def terrain_features(z, water, hs, occ, dist_coast) -> dict:
    """Every terrain feature the model reads, cropped to the box. z, water, hs, occ are on the margin grid."""
    from scipy.ndimage import maximum_filter, minimum_filter
    from susceptibility.bluespots import priority_flood
    z = np.asarray(z, np.float32).astype(np.float64)       # round 3 cached the elevation as float32
    k = MARGIN

    def crop(a):                    # a copy, so the margin-sized array can be freed
        return a[k:a.shape[0] - k, k:a.shape[1] - k].copy()
    size = 2 * MARGIN + 1
    zb = crop(z)
    out = {"slope_glo30": crop(_slope(z)), "curv_glo30": crop(_laplacian(z) * 1000.0),
           "tpi990_glo30": crop(z - _nan_mean(z, 33)), "relmin2km_glo30": crop(z - _nan_min(z, size)),
           "depr_glo30": crop(priority_flood(z)[0] - z), "handmap_glo30": crop(_above(z, water)),
           "elev_glo30": zb}
    with np.errstate(invalid="ignore", divide="ignore"):
        h = crop(hs).astype(np.float64) + 1.0
        out["log_hs_acc"] = np.where(np.isfinite(h) & (h > 0), np.log10(h), np.nan)
    ok = np.isfinite(zb)
    if not ok.any():
        raise Missing("input not available here: elevation")
    ranks = np.full(zb.shape, np.nan)
    ranks[ok] = np.argsort(np.argsort(zb[ok], kind="stable"), kind="stable") / max(1, ok.sum() - 1)
    out["elev_pct"], out["elev_above_p10_m"] = ranks, zb - np.nanpercentile(zb, 10)
    acc, up_tan, tan_s = _d8(z)
    area = np.fmax(acc * PIXEL_M ** 2 / 1e6, hs * 0.2)
    chan = (acc * PIXEL_M ** 2 / 1e6 >= 0.5) | np.asarray(water, bool)
    out["log_acc30"] = crop(np.log10(np.maximum(area, 1e-4) * 1e6 / PIXEL_M ** 2))
    out["hand_d8_m"] = crop(_above(z, chan))
    zmin = minimum_filter(np.where(np.isfinite(z), z, np.inf), size, mode="nearest")
    zmax = maximum_filter(np.where(np.isfinite(z), z, -np.inf), size, mode="nearest")
    with np.errstate(invalid="ignore", divide="ignore"):
        out["valley_floor"] = crop((z - zmin) / np.where(zmax - zmin > 0, zmax - zmin, np.nan))
    out["spi"] = crop(np.log(area * 1e6 / PIXEL_M ** 2 * tan_s + 1.0))
    out["upslope_mean_slope"] = crop(up_tan)
    out["kirpich_tc_min"] = crop(0.0195 * np.power(1.4 * np.power(area, 0.6) * 1000.0, 0.77)
                                 * np.power(np.clip(up_tan, 1e-4, None), -0.385))
    for f in ("sea_spill_m", "shield_depth_m", "sea_conn_1m", "sea_conn_2m", "sea_conn_3m"):
        out[f] = np.full(zb.shape, np.nan)
    if np.isfinite(dist_coast).any() and np.nanmin(dist_coast) <= 6000.0:
        sea = (occ >= 80.0) & np.isfinite(z) & (z <= 1.0)
        if sea.any():
            spill = _fill(z, sea)
            out["sea_spill_m"], out["shield_depth_m"] = crop(spill), crop(spill - z)
            for lv in (1, 2, 3):
                out[f"sea_conn_{lv}m"] = crop((spill <= lv).astype(float))
    return out


# ── the area's date ─────────────────────────────────────────────────────
def wettest_3_days(lon, lat, today=None) -> dict:
    """The end date of the area's largest 3-day IMERG total in the last 20 full calendar years, from S2_FROM."""
    import ee
    y1 = (today or dt.date.today()).year - 1
    y0 = max(y1 - YEARS + 1, S2_FROM)
    pt = ee.Geometry.Point([lon, lat])
    c = ee.ImageCollection("NASA/GPM_L3/IMERG_V07").select("precipitation")

    def partial(a):
        def day(k):
            s = a.advance(k, "day")
            return c.filterDate(s, s.advance(1, "day")).sum().multiply(0.5)
        return day

    def year(y):
        a, n = ee.Date(f"{y}-01-01"), (dt.date(y + 1, 1, 1) - dt.date(y, 1, 1)).days
        if c.filterDate(f"{y}-01-01", f"{y + 1}-01-01").size().getInfo() < 48 * n:
            raise Missing(f"IMERG is incomplete for {y}")
        d = ee.ImageCollection(ee.List.sequence(0, n - 1).map(partial(a))).toBands().reduceRegion(
            ee.Reducer.first(), pt, 1000).getInfo()
        v = [d.get(f"{k}_precipitation") for k in range(n)]
        if any(q is None or not (0 <= q < 3000) for q in v):
            raise Missing(f"IMERG has no valid value here in {y}")
        return [(dt.date(y, 1, 1) + dt.timedelta(days=k), float(q)) for k, q in enumerate(v)]
    with ThreadPoolExecutor(5) as pool:
        days = [q for v in pool.map(year, range(y0, y1 + 1)) for q in v]
    x = np.array([v for _, v in days])
    s3 = x[:-2] + x[1:-1] + x[2:]
    k = int(np.argmax(s3))
    return {"date": days[k + 2][0].isoformat(), "mm": float(s3[k]), "years": [y0, y1]}


# ── inputs ──────────────────────────────────────────────────────────────
def osm(clause, bbox, label):
    """Overpass elements, or Missing: a failed look-up is never 'none'."""
    from vector.sources import CACHE_DIR, _fetch_clause, bbox_key
    p = os.path.join(CACHE_DIR, "osm", f"{bbox_key('m3', bbox)}__{label}.json")
    els = _fetch_clause(clause, bbox, p)
    if els is None:
        raise Missing(f"the OpenStreetMap look-up failed ({label})")
    return els


def _water(els, t, shape, crs):
    from pyproj import Transformer
    from rasterio.features import rasterize
    from shapely.geometry import LineString, Polygon, mapping
    tr = Transformer.from_crs(4326, crs, always_xy=True)
    shapes = []
    for el in els:
        rings = [el["geometry"]] if el.get("type") == "way" and el.get("geometry") else []
        rings += [m["geometry"] for m in el.get("members", []) or [] if m.get("geometry")]
        for g in rings:
            xy = [tr.transform(p["lon"], p["lat"]) for p in g]
            if len(xy) >= 4 and xy[0] == xy[-1]:
                shapes += [mapping(Polygon(xy)), mapping(LineString(xy))]
            elif len(xy) >= 2:
                shapes.append(mapping(LineString(xy)))
    if not shapes:
        return np.zeros(shape, bool)
    return rasterize(((s, 1) for s in shapes), out_shape=shape, transform=t, all_touched=True, fill=0,
                     dtype="uint8").astype(bool)


def canals(els, t, shape, crs):
    from pyproj import Transformer
    from rasterio.features import rasterize
    from scipy import ndimage as nd
    from shapely.geometry import LineString, mapping
    tr = Transformer.from_crs(4326, crs, always_xy=True)
    lines = [mapping(LineString([tr.transform(p["lon"], p["lat"]) for p in el["geometry"]]))
             for el in els if len(el.get("geometry") or []) >= 2]
    if not lines:
        return np.full(shape, 5000.0), np.zeros(shape)
    m = rasterize([(g, 1) for g in lines], out_shape=shape, transform=t, all_touched=True, fill=0).astype(bool)
    k = int(250 / PIXEL_M)
    yy, xx = np.mgrid[-k:k + 1, -k:k + 1]
    n = nd.convolve(m.astype(np.float32), ((xx ** 2 + yy ** 2) <= k * k).astype(np.float32), mode="constant")
    return np.minimum(nd.distance_transform_edt(~m) * PIXEL_M, 5000.0), n


def box(lon, lat):
    from susceptibility.hydro_rasters import utm_grid
    h = SIDE_M / 2
    dlat, dlon = h / 111_320.0, h / (111_320.0 * math.cos(math.radians(lat)))
    return utm_grid((round(lon - dlon, 6), round(lat - dlat, 6), round(lon + dlon, 6), round(lat + dlat, 6)))


def features(t, shape, crs, event: str, rain=None) -> dict:
    """{feature: array on the box grid}, for the event date (YYYY-MM-DD). `rain`: rain_reads' layers, if read."""
    import ee
    from affine import Affine
    from scipy.ndimage import distance_transform_edt
    from configs.coastal_constants import COASTAL_SEARCH_RADIUS_KM
    from ingestion.coastal import BIG_ISLANDS_ASSET, MAINLANDS_ASSET, SMALL_ISLANDS_ASSET
    from susceptibility.hydro_rasters import compute_pixels, fetch_hydro_rasters, grid_lonlat_bounds, layer
    d = dt.date.fromisoformat(event)
    k = MARGIN
    te = Affine(t.a, 0, t.c - k * t.a, 0, t.e, t.f - k * t.e)
    she = (shape[0] + 2 * k, shape[1] + 2 * k)
    ext, ll = grid_lonlat_bounds(te, she, crs), grid_lonlat_bounds(t, shape, crs)
    s2 = (ee.ImageCollection("COPERNICUS/S2_HARMONIZED").filterBounds(ee.Geometry.Rectangle(list(ll)))
          .filterDate(f"{d.year - 1}-01-01", f"{d.year}-01-01")
          .linkCollection(ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"), ["cs_cdf"]))
    if s2.size().getInfo() == 0:
        raise Missing(f"input not available here: no Sentinel-2 image in {d.year - 1}, the year before the wettest "
                      f"3 days on record ({event})")
    ms = sorted({((d.month - 2) % 12) + 1, d.month, (d.month % 12) + 1})
    s1 = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(ee.Geometry.Rectangle(list(ll)))
          .filter(ee.Filter.eq("instrumentMode", "IW"))
          .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")).select("VV")
          .filterDate(f"{d.year - 3}-01-01", f"{d.year}-01-01")
          .filter(ee.Filter.calendarRange(ms[0], ms[-1], "month")))      # round 3's range, as it was
    if s1.size().getInfo() == 0:
        raise Missing(f"input not available here: no Sentinel-1 pass in the 3 years before the wettest 3 days on record "
                      f"({event})")
    jm = (ee.ImageCollection("JRC/GSW1_4/MonthlyHistory")
          .filter(ee.Filter.inList("year", [y for y in range(d.year - 5, d.year) if y <= 2021]))
          .filter(ee.Filter.inList("month", ms)).select("water"))
    if jm.size().getInfo() == 0:
        raise Missing("input not available here: no JRC monthly water record in the 5 years before the wettest 3 days "
                      f"on record ({event})")
    # the slow look-ups run side by side: OpenStreetMap (two at a time, as everywhere in the app) and the rain layers
    pad = 0.02
    pool, net = ThreadPoolExecutor(1), ThreadPoolExecutor(2)
    rain_f = pool.submit(lambda: rain if rain is not None else
                         fetch_hydro_rasters(ll, t, shape, crs, d.year, rainfall=True, water_history=False))
    can_f = net.submit(osm, CANAL_CLAUSE, (ll[0] - pad, ll[1] - pad, ll[2] + pad, ll[3] + pad), "canals")
    wat_f = [net.submit(osm, c, ext, f"water_{n}") for n, c in WATER_CLAUSES.items()]
    pool.shutdown(wait=False)
    net.shutdown(wait=False)
    reg = ee.Geometry.Rectangle(list(ext))
    glo = ee.ImageCollection("COPERNICUS/DEM/GLO30_2024_1").filterBounds(reg)
    dem = glo.mosaic().select("DEM").setDefaultProjection(ee.Image(glo.first()).select("DEM").projection())
    m = compute_pixels(ee.Image.cat([
        dem.resample("bilinear").rename("dem"), ee.Image("WWF/HydroSHEDS/15ACC").select(0).rename("hs"),
        ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0).rename("occ")]), te, she, crs, "m3 margin")
    can, wat = can_f.result(), [e for f in wat_f for e in f.result()]
    water = _water(wat, te, she, crs) | ~(np.isfinite(m["occ"]) & (m["occ"] < 80.0))
    del wat                         # the job's memory peak is here: drop each input once it's used
    region = ee.Geometry.Rectangle(list(ll)).buffer(COASTAL_SEARCH_RADIUS_KM * 1000.0)
    land = (ee.FeatureCollection(MAINLANDS_ASSET).merge(ee.FeatureCollection(BIG_ISLANDS_ASSET))
            .merge(ee.FeatureCollection(SMALL_ISLANDS_ASSET)).filterBounds(region))
    cap = COASTAL_SEARCH_RADIUS_KM * 1000.0
    coast = (ee.Image().byte().paint(land, 1, 1).fastDistanceTransform(2048, "pixels", "squared_euclidean").sqrt()
             .multiply(ee.Image.pixelArea().sqrt())).min(cap).unmask(cap)
    wy = max([y for y in WORLDCOVER if y < d.year] or [min(WORLDCOVER)])
    wc = ee.ImageCollection(WORLDCOVER[wy]).first().select("Map")
    proj = wc.projection()
    fr = [wc.eq(v).rename(f"wc_{n}").toFloat().setDefaultProjection(proj)
          .reduceResolution(ee.Reducer.mean(), maxPixels=64) for n, v in WC_CLASSES.items()]
    ndvi = s2.map(lambda i: i.normalizedDifference(["B8", "B4"]).rename("ndvi_pre")
                  .updateMask(i.select("cs_cdf").gte(0.60))).median()
    b = compute_pixels(ee.Image.cat([
        ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("recurrence").rename("jrc_recurrence"), *fr, ndvi]),
        t, shape, crs, "m3 box")
    val = jm.map(lambda i: i.gt(0)).sum()
    e = compute_pixels(ee.Image.cat([
        jm.map(lambda i: i.eq(2)).sum().divide(val.max(1)).updateMask(val.gt(0)).rename("wl_jrc_month_prior"),
        s1.map(lambda i: i.lt(-15)).mean().rename("s1").reproject(crs=crs, scale=10)
        .reduceResolution(ee.Reducer.mean(), maxPixels=64).rename("wl_s1_season_prior"),
        ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR").select("volumetric_soil_water_layer_1")
        .filterDate((d - dt.timedelta(days=7)).isoformat(), d.isoformat()).mean().rename("wl_sm_antecedent")]).toFloat(),
        t, shape, crs, "m3 event")
    x = compute_pixels(ee.Image.cat([coast.rename("dist_coast_m"), ee.Image("JRC/GHSL/P2023A/GHS_BUILT_S/2020").select(0)
                                     .divide(1e4).rename("ghsl_built_frac")]), t, shape, crs, "m3 extra")
    r = rain_f.result()
    rain = {}
    for f, name in (("rain_p999_mm_h", "rain_intensity_mm_h"), ("rain_design_day_mm",) * 2, ("rain_annual_mm",) * 2,
                    ("clay_pct",) * 2):
        v = layer(r, name)
        if v is None:
            raise Missing(f"input not available here: {name}")
        rain[f] = v
    out = terrain_features(m.pop("dem"), water, m.pop("hs"), m["occ"], x["dist_coast_m"])
    c = slice(k, k + shape[0]), slice(k, k + shape[1])
    out["dist_water_m"] = np.minimum(distance_transform_edt(~water) * PIXEL_M, k * PIXEL_M)[c] if water.any() \
        else np.full(shape, k * PIXEL_M)
    out["jrc_occurrence"] = m.pop("occ")[c].copy()
    del water
    out["wl_canal_dist_m"], out["wl_canal_len_250"] = canals(can, t, shape, crs)
    out.update(b, **e, **x, **rain)
    return {f: np.asarray(v, np.float32) for f, v in out.items()}       # round 3's tables are float32


def rain_reads(lon, lat, today=None):
    """(the wettest days, the rain layers for them): minutes of Earth Engine time and little memory."""
    from susceptibility.hydro_rasters import fetch_hydro_rasters, grid_lonlat_bounds
    ev = wettest_3_days(lon, lat, today)
    t, shape, crs = box(lon, lat)
    year = dt.date.fromisoformat(ev["date"]).year
    return ev, fetch_hydro_rasters(grid_lonlat_bounds(t, shape, crs), t, shape, crs, year, rainfall=True,
                                   water_history=False)


def area_score(lon, lat, today=None, rain=None) -> dict:
    """`rain`: a callable giving rain_reads(lon, lat, today), when a run has started those reads earlier."""
    ev, r = rain() if rain else (wettest_3_days(lon, lat, today), None)
    t, shape, crs = box(lon, lat)
    f = features(t, shape, crs, ev["date"], rain=r)
    s = score(f, load_model()).reshape(shape)
    return {"score": s, "grid": {"crs": crs, "transform": list(t)[:6], "shape": list(shape)},
            "jrc_pct": f["jrc_occurrence"], "event": ev}


def export(frozen, path=MODEL):
    """Write MODEL from the frozen pickle (needs LightGBM and scikit-learn; run once)."""
    import sys
    sys.path.insert(0, os.path.expanduser("~/.cache/geowatch/flood_learned/pylib"))
    import pickle
    raw = open(frozen, "rb").read()
    if hashlib.sha256(raw).hexdigest() != FROZEN_SHA:
        raise RuntimeError("not the frozen model")
    m = pickle.loads(raw)
    txt = m["lgbm"].booster_.model_to_string(num_iteration=m["lgbm"].booster_.best_iteration or -1)
    A = {k: [] for k in ("feat", "thr", "dec", "left", "right", "leaf")}
    ns, ls = [0], [0]
    for blk in txt.split("\nTree=")[1:]:
        kv = dict(x.split("=", 1) for x in blk.split("\n\n")[0].splitlines()[1:] if "=" in x)
        if int(kv["num_cat"]) != 0 or int(kv.get("is_linear", 0)):
            raise RuntimeError("categorical or linear trees are not supported")
        if int(kv["num_leaves"]) > 1:
            for k, src, ty in (("feat", "split_feature", int), ("thr", "threshold", float), ("dec", "decision_type", int),
                               ("left", "left_child", int), ("right", "right_child", int)):
                A[k] += [ty(v) for v in kv[src].split()]
        A["leaf"] += [float(v) for v in kv["leaf_value"].split()]
        ns.append(len(A["feat"]))
        ls.append(len(A["leaf"]))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np.savez_compressed(path, frozen_sha256=np.array(FROZEN_SHA), feats=np.array(list(m["feats"])),
                        coef=m["base"].coef_[0, 0], intercept=m["base"].intercept_[0], **{"lambda": float(m["lambda"])},
                        feat=np.array(A["feat"], np.int32), thr=np.array(A["thr"], np.float64),
                        dec=np.array(A["dec"], np.int8), left=np.array(A["left"], np.int32),
                        right=np.array(A["right"], np.int32), leaf=np.array(A["leaf"], np.float64),
                        node_start=np.array(ns), leaf_start=np.array(ls))
