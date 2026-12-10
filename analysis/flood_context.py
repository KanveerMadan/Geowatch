"""
M7 dam failure and M11 tsunami as context notes: untested, never a score. Each note fires on a fixed condition and
says only that. When the condition isn't met nothing is said, which doesn't mean the area is safe.

Dam: a dam upstream of the area on the same river network, within 50 km along the river (HydroSHEDS 15 s flow
directions). Dam points come from GOODD (CC0) or, where GOODD has none near the area, OpenStreetMap waterway=dam
(ODbL). GRanD is not used because its licence is non-commercial only and forbids redistribution without written
permission.

Tsunami: the area is within 5 km of the coast, has ground below 20 m, and NOAA NCEI recorded tsunami run-ups within
300 km.
"""
from __future__ import annotations

import functools
import math
import os

import numpy as np

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "flood")
DAM_KM = 50.0
COAST_KM = 5.0
LOW_M = 20.0
RUNUP_KM = 300.0
HS_PX = 1 / 240                 # HydroSHEDS 15 s
DAM_TEXT = "A dam lies about {km:.0f} km upstream ({name}). Flooding from a dam failure is not assessed here."
TSUNAMI_TEXT = "Low coastal ground in a region with recorded tsunamis. Tsunami flooding is not assessed here."
SOURCES = {"embankment_dam_breach": ["GOODD (Mulligan et al. 2020, CC0)", "OpenStreetMap contributors (ODbL)",
                                     "HydroSHEDS v1 15 s flow directions (WWF)"],
           "tsunami": ["NOAA NCEI/WDS Global Historical Tsunami Database (doi:10.7289/V5PN93H7)",
                       "Global Shoreline Dataset (sat-io)", "FABDEM v1-2 elevation"]}


@functools.lru_cache(maxsize=None)
def points(name):
    z = np.load(os.path.join(DATA, name), allow_pickle=False)
    return z["lon"].astype(float), z["lat"].astype(float)


def km_from(lon0, lat0, lon, lat):
    p0, p = np.radians(lat0), np.radians(lat)
    a = np.sin((p - p0) / 2) ** 2 + np.cos(p0) * np.cos(p) * np.sin(np.radians(lon - lon0) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(np.minimum(a, 1.0)))


def window(bbox, km):
    """A HydroSHEDS-aligned lon/lat grid reaching `km` beyond the area on every side."""
    w, s, e, n = bbox
    dy = km / 111.32
    dx = dy / max(0.1, math.cos(math.radians((s + n) / 2)))
    x0, y1 = math.floor((w - dx) / HS_PX) * HS_PX, math.ceil((n + dy) / HS_PX) * HS_PX
    W, H = math.ceil((e + dx - x0) / HS_PX), math.ceil((y1 - s + dy) / HS_PX)
    return {"crs": "EPSG:4326", "transform": [HS_PX, 0.0, x0, 0.0, -HS_PX, y1], "shape": [H, W]}


def downstream_km(d, acc, r, c, hit, max_km, lat0):
    """Distance (km) along the flow from cell (r, c) to the first cell where `hit` is true, or None within max_km.
    The start snaps to the largest-accumulation cell next to it: a dam point sits on its river, not always on the
    river's cell."""
    from validation.inputs import D8
    H, W = d.shape
    nb = [(r + i, c + j) for i in (-1, 0, 1) for j in (-1, 0, 1) if 0 <= r + i < H and 0 <= c + j < W]
    r, c = max(nb, key=lambda q: np.nan_to_num(acc[q], nan=-1.0))
    ky = 111.32 * HS_PX
    kx = ky * math.cos(math.radians(lat0))
    km = 0.0
    while km <= max_km:
        if hit[r, c]:
            return km
        step = D8.get(int(d[r, c])) if np.isfinite(d[r, c]) else None
        if step is None:
            return None
        r, c = r + step[0], c + step[1]
        if not (0 <= r < H and 0 <= c < W):
            return None
        km += math.hypot(step[0] * ky, step[1] * kx)
    return None


def nearest_upstream(dams, bbox, flow):
    """(km, name) of the dam closest upstream along the river, or None. `dams` is [(lon, lat, name)]."""
    from validation import grid as G
    g, d, acc = flow
    lon, lat = G.cell_lonlat(g)
    w, s, e, n = bbox
    hit = (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)
    t = g["transform"]
    best = None
    for x, y, name in dams:
        r, c = int((y - t[5]) / t[4]), int((x - t[2]) / t[0])
        if not (0 <= r < d.shape[0] and 0 <= c < d.shape[1]):
            continue
        km = downstream_km(d, acc, r, c, hit, DAM_KM, (s + n) / 2)
        if km is not None and (best is None or km < best[0]):
            best = (km, name)
    return best


def osm_dams(bbox):
    """OpenStreetMap waterway=dam in the box as [(lon, lat, name)]; a failed look-up raises, it is never 'none'."""
    from susceptibility.waterlogging_r3 import osm
    out = []
    for el in osm('nw["waterway"="dam"]', bbox, "dams"):
        pts = el.get("geometry") or ([{"lon": el["lon"], "lat": el["lat"]}] if "lon" in el else [])
        if pts:
            name = (el.get("tags") or {}).get("name")
            out.append((float(np.mean([p["lon"] for p in pts])), float(np.mean([p["lat"] for p in pts])),
                        f"{name}, OpenStreetMap" if name else "OpenStreetMap"))
    return out


def dam(bbox):
    import ee
    from validation import inputs as I
    from validation import protocol as P
    g = window(bbox, DAM_KM)
    h = I.pixels(ee.Image.cat([ee.Image(P.HS_DIR).select(0).rename("d"), ee.Image(P.HS_ACC).select(0).rename("a")])
                 .toFloat(), g, "hydrosheds 15s")
    flow = (g, h["d"], h["a"])
    t, (H, W) = g["transform"], g["shape"]
    w, s, e, n = t[2], t[5] + H * t[4], t[2] + W * t[0], t[5]
    x, y = points("goodd_dams.npz")
    near = (x >= w) & (x <= e) & (y >= s) & (y <= n)
    hit = nearest_upstream([(a, b, "GOODD") for a, b in zip(x[near], y[near])], bbox, flow)
    if hit is None:
        hit = nearest_upstream(osm_dams((w, s, e, n)), bbox, flow)
    return None if hit is None else DAM_TEXT.format(km=max(1.0, hit[0]), name=hit[1])


def tsunami(bbox, terrain):
    """`terrain(bbox)` -> (grid, terrain, usable cells), the flood stage's shared read."""
    from ingestion.coastal import get_coastline_context
    w, s, e, n = bbox
    x, y = points("tsunami_runups.npz")
    if not (km_from((w + e) / 2, (s + n) / 2, x, y) <= RUNUP_KM).any():
        return None
    km = get_coastline_context(w, s, e, n, search_radius_km=COAST_KM)["distance_km"]
    if km is None or km > COAST_KM:
        return None
    from analysis.flood_area import inside
    g, t, keep = terrain(bbox)
    z = np.asarray(t["elevation_m"], float)
    low = inside(g, bbox) & keep & np.isfinite(z) & (z < LOW_M)
    return TSUNAMI_TEXT if low.any() else None


NOTES = {"embankment_dam_breach": dam, "tsunami": tsunami}
