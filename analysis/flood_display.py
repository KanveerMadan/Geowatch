"""
How the Flood tab reads for a person (FLOOD_RESULTS.md, "App display rules"). Nothing here changes a validated
method's score or the order of its cells.

1. Which flood types fit the place: plain facts about it (a river nearby, slope, heavy-rain days, the sea, snow,
   frost, glacial lakes), each checked against a fixed rule. A type that doesn't fit isn't computed or shown.
2. Evidence strength: one number in [0, 1] per type, from its own facts. The strongest is the headline. Scores of
   different types are never compared: each only orders the cells of one area.
3. Levels: "Floods first" and "Can flood" are two cuts of the method's own score, placed where its order best matches
   a physical measure that doesn't depend on the drawn box (height above the river, a hollow that holds water, ground
   below the sea's highest level). A cut never reorders cells.

Every threshold is in RULES.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import math
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from validation import grid as G

RULES = {
    # which types fit the place
    "river_upa_km2": 100.0,         # CHOICE: a river drains at least this much land (MERIT Hydro upstream area)
    "river_km": 2.0,                # CHOICE: a river this close to the area
    "river_wet_share": 0.01,        # CHOICE: share of the ground within river_km that JRC saw under water at times
    "river_wet_full": 0.05,         # CHOICE: ... at which that share counts as full evidence
    "flat_deg": 2.0,                # CHOICE: mean slope of the area at most this for waterlogging and surface water
    "heavy_rain_mm": 50.0,          # CHOICE: a heavy-rain day (daily total, CHIRPS; ERA5-Land beyond 50 degrees)
    "wet_days": 0.5,                # CHOICE: heavy-rain days a year for a wet climate
    "wet_days_full": 3.0,           # CHOICE: ... at which rain counts as full evidence
    "built_share": 0.10,            # CHOICE: built-up share of the area for surface water
    "built_full": 0.50,             # CHOICE: ... at which it counts as full evidence
    "steep_deg": 5.0,               # CHOICE: mean slope of the area for flash floods, or
    "relief_m": 300.0,              # CHOICE: height difference within relief_window_km of the area
    "relief_window_km": 5.0,        # CHOICE
    "relief_full_m": 1000.0,        # CHOICE: ... at which it counts as full evidence
    "flash_upa_km2": 2.0,           # CHOICE: a stream in the area drains at least this much (water collects there)
    "flash_days": 0.5,              # CHOICE: heavy-rain days a year for flash floods
    "sea_km": 8.0,                  # the existing coastal window (part B: the 2 km box and its 3 km margin)
    "coast_low_m": 1.0,             # CHOICE: lowest ground of the area at most this above the sea's highest level
    "coast_low_full_m": 3.0,        # CHOICE
    "snow_pct": 50.0,               # CHOICE: a snowy month (ERA5-Land monthly snow cover)
    "snow_km": 20.0,                # CHOICE: snow in the area or within this distance (its upstream ground)
    "snow_months": 1.0,             # CHOICE: snowy months a year, averaged over snow_years
    "snow_months_full": 5.0,        # CHOICE
    "snow_years": (2015, 2024),     # CHOICE
    "rain_years": (2005, 2024),     # CHOICE
    "ice_coldest_c": -3.0,          # CHOICE: coldest month's mean air temperature at most this for a river to freeze
    "ice_coldest_full_c": -10.0,    # CHOICE
    # the GLOF reach is the method's tested path length (analysis/flood_area.py: M6_PATH_CELLS)
    # ties between equal strengths (CHOICE): this order
    "order": ("fluvial", "coastal", "flash_flood", "waterlogging", "pluvial", "snowmelt_ice_jam", "ice_jam",
              "debris_flow_glof"),
    # levels: cuts of each method's own score, placed by these physical measures
    "river_first_m": 2.0,           # CHOICE: height above the nearest river below this: "Floods first"
    "river_can_m": 5.0,             # CHOICE: ... below this: "Can flood" (river, snowmelt, ice jam)
    "stream_first_m": 2.0,          # CHOICE: height above the nearest stream (MERIT >= 10 km2): flash flood
    "stream_can_m": 5.0,            # CHOICE
    "hollow_m": 0.3,                # CHOICE: depth of a hollow that holds water: "Floods first" (waterlogging,
    #                                 surface water)
    "low_flat_deg": 1.0,            # CHOICE: flat, low, slow-draining: slope at most this and
    "low_m": 1.0,                   # CHOICE: at most this above the lowest ground within low_window_m
    "low_window_m": 600.0,          # CHOICE
    "sea_can_m": 1.0,               # CHOICE: sea-connected ground below the sea's highest level: "Floods first";
    #                                 up to this above it: "Can flood"
    "permanent_water_pct": 80.0,    # the methods' own permanent-water cut (JRC occurrence)
    # the panel
    "same_map": 0.95,               # CHOICE: two types whose maps agree on this share of the area's coloured ground
    #                                 are one option
    "road_m": 300.0,                # CHOICE: a named road this close to the ground that floods first is named
    "strip_m": 150.0,               # CHOICE: ground this close to the river is "the strip along the river" when
    "strip_share": 0.5,             # CHOICE: ... this share of the ground that floods first is
}

NONE, CAN, FIRST, WATER = 0, 1, 2, 3
FACTS_OF = {"fluvial": ("river_km", "river_name", "wet_share"),
            "waterlogging": ("slope_deg", "heavy_rain_days"),
            "pluvial": ("slope_deg", "heavy_rain_days", "built_share"),
            "flash_flood": ("slope_deg", "relief_m", "stream_upa_km2", "heavy_rain_days"),
            "coastal": ("coast_km", "sea_level_m", "lowest_m"),
            "snowmelt_ice_jam": ("snow_months",),
            "ice_jam": ("river_km", "river_name", "coldest_month_c"),
            "debris_flow_glof": ("lake_km",)}

# The sources each type's check can't be made without (the OpenStreetMap rivers only add to MERIT's).
NEEDS = {"fluvial": ("terrain",), "waterlogging": ("terrain", "climate"), "pluvial": ("terrain", "climate"),
         "flash_flood": ("terrain", "climate"), "coastal": ("coast", "terrain"), "snowmelt_ice_jam": ("climate",),
         "ice_jam": ("terrain", "climate"), "debris_flow_glof": ("lakes",)}


# ── 1. facts about the place ────────────────────────────────────────────
def _centre(bbox):
    w, s, e, n = bbox
    return (w + e) / 2, (s + n) / 2


def _side_m(bbox):
    w, s, e, n = bbox
    lat = (s + n) / 2
    return max((e - w) * 111_320.0 * math.cos(math.radians(lat)), (n - s) * 111_320.0)


def terrain_facts(bbox) -> dict:
    """Rivers, past water, slope, relief, built-up share and the area's lowest ground (Earth Engine, two requests)."""
    import ee
    from validation import inputs as I
    from validation import protocol as P
    lon, lat = _centre(bbox)
    g = G.box_grid(lon, lat, _side_m(bbox) + 2000.0 * RULES["river_km"], 90.0)
    m = ee.Image(P.MERIT)
    img = ee.Image.cat([m.select("upa").rename("upa"),
                        ee.Image(P.JRC).select("occurrence").unmask(0).rename("occ")]).toFloat()
    area = ee.Geometry.Rectangle(list(bbox))
    dem = I.fabdem().select(0)
    stats = ee.Dictionary({
        "slope": ee.Terrain.slope(dem).reduceRegion(ee.Reducer.mean(), area, 30, maxPixels=1e8).values().get(0),
        "low": dem.reduceRegion(ee.Reducer.min(), area, 30, maxPixels=1e8).values().get(0),
        "relief": dem.reduceRegion(ee.Reducer.minMax(), area.buffer(1000.0 * RULES["relief_window_km"]), 90,
                                   maxPixels=1e8),
        "built": ee.Image("JRC/GHSL/P2023A/GHS_BUILT_S/2020").select(0).divide(1e4)
        .reduceRegion(ee.Reducer.mean(), area, 100, maxPixels=1e8).values().get(0)})
    with ThreadPoolExecutor(2) as pool:
        st = pool.submit(stats.getInfo)
        a = I.pixels(img, g, "place facts")
        st = st.result()
    upa, occ = np.asarray(a["upa"], float), np.asarray(a["occ"], float)
    lon_c, lat_c = G.cell_lonlat(g)
    w, s, e, n = bbox
    inside = (lon_c >= w) & (lon_c <= e) & (lat_c >= s) & (lat_c <= n)
    river = np.nan_to_num(upa, nan=0.0) >= RULES["river_upa_km2"]
    out = {"wet_share": float(((occ >= 1) & (occ < RULES["permanent_water_pct"])).mean()) if np.isfinite(occ).any()
           else None,
           "stream_upa_km2": float(np.nanmax(np.where(inside, upa, np.nan))) if np.isfinite(upa[inside]).any() else 0.0,
           "slope_deg": st["slope"], "lowest_m": st["low"], "built_share": st["built"]}
    lo_hi = [v for v in (st["relief"] or {}).values() if v is not None]
    if len(lo_hi) == 2:
        out["relief_m"] = max(lo_hi) - min(lo_hi)
    if river.any():
        from scipy import ndimage as nd
        d = nd.distance_transform_edt(~river) * 90.0 / 1000.0
        out["river_km"] = round(float(d[inside].min()), 2) if inside.any() else None
    else:
        out["river_km"] = None
    return out


def climate_facts(bbox) -> dict:
    """Heavy-rain days a year, snowy months a year within snow_km, and the coldest month's mean temperature."""
    import ee
    lon, lat = _centre(bbox)
    pt = ee.Geometry.Point([lon, lat])
    y0, y1 = RULES["rain_years"]
    n_years = y1 - y0 + 1
    span = (f"{y0}-01-01", f"{y1 + 1}-01-01")
    if abs(lat) < 50:
        rain = ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY").filterDate(*span).select("precipitation")
        heavy = rain.map(lambda i: i.gte(RULES["heavy_rain_mm"])).sum()
        scale = 5566
    else:
        rain = ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR").filterDate(*span).select("total_precipitation_sum")
        heavy = rain.map(lambda i: i.multiply(1000).gte(RULES["heavy_rain_mm"])).sum()
        scale = 11132
    s0, s1 = RULES["snow_years"]
    era = ee.ImageCollection("ECMWF/ERA5_LAND/MONTHLY_AGGR").filterDate(f"{s0}-01-01", f"{s1 + 1}-01-01")
    snowy = era.select("snow_cover").map(lambda i: i.gte(RULES["snow_pct"])).sum().divide(s1 - s0 + 1)
    t = era.select("temperature_2m")
    coldest = ee.ImageCollection(ee.List.sequence(1, 12).map(
        lambda mo: t.filter(ee.Filter.calendarRange(mo, mo, "month")).mean())).min()
    d = ee.Dictionary({
        "rain": heavy.reduceRegion(ee.Reducer.first(), pt, scale).values().get(0),
        "snow": snowy.reduceRegion(ee.Reducer.max(), pt.buffer(1000.0 * RULES["snow_km"]), 11132).values().get(0),
        "cold": coldest.reduceRegion(ee.Reducer.first(), pt, 11132).values().get(0)}).getInfo()
    return {"heavy_rain_days": None if d["rain"] is None else round(d["rain"] / n_years, 2),
            "snow_months": None if d["snow"] is None else round(d["snow"], 2),
            "coldest_month_c": None if d["cold"] is None else round(d["cold"] - 273.15, 1)}


def osm_rivers(bbox) -> dict:
    """The nearest OpenStreetMap river within river_km: its distance and name. A failed look-up raises."""
    import shapely
    from pyproj import Transformer
    from shapely.ops import transform
    from susceptibility.waterlogging_r3 import osm
    lon, lat = _centre(bbox)
    pad = RULES["river_km"] / 111.32
    w, s, e, n = bbox
    big = (w - pad / math.cos(math.radians(lat)), s - pad, e + pad / math.cos(math.radians(lat)), n + pad)
    to_u = Transformer.from_crs(4326, G.utm_crs(lon, lat), always_xy=True).transform
    area = transform(to_u, shapely.box(*bbox))
    best = None
    for el in osm('way["waterway"="river"]', big, "rivers"):
        pts = [(p["lon"], p["lat"]) for p in el.get("geometry") or [] if p]
        if len(pts) < 2:
            continue
        km = transform(to_u, shapely.LineString(pts)).distance(area) / 1000.0
        name = (el.get("tags") or {}).get("name:en") or (el.get("tags") or {}).get("name")
        if km <= RULES["river_km"] and (best is None or (km, not name) < (best[0], not best[1])):
            best = (km, name)
    return {"osm_river_km": None if best is None else round(best[0], 2), "river_name": best and best[1]}


def coast_facts(bbox) -> dict:
    """Distance to the Natural Earth coastline (the file part B used) and the sea's highest level 2005-2024 (GTSM)."""
    import shapely
    from pyproj import Transformer
    from shapely.ops import transform
    from analysis.flood_area import _coastline, sea_level
    lon, lat = _centre(bbox)
    coast = _coastline().geometry.values
    c = shapely.Point(lon, lat)
    tree = shapely.STRtree(coast)
    d0 = coast[tree.nearest(c)].distance(c)
    to_u = Transformer.from_crs(4326, G.utm_crs(lon, lat), always_xy=True).transform
    km = min(transform(to_u, coast[i]).distance(transform(to_u, shapely.box(*bbox)))
             for i in tree.query(c.buffer(d0 + 0.2))) / 1000.0
    out = {"coast_km": round(km, 2)}
    if km <= RULES["sea_km"]:
        out["sea_level_m"] = round(sea_level(lon, lat)["level_m"], 2)
    return out


def lake_facts(bbox) -> dict:
    from analysis.flood_area import M6_PATH_CELLS, _gap_m, lakes
    reach = M6_PATH_CELLS * 30.0 * math.sqrt(2)
    near = [_gap_m(k, bbox) for k in lakes()]
    d = min(near) if near else None
    return {"lake_km": None if d is None or d > reach else round(d / 1000.0, 1), "lake_reach_km": round(reach / 1000, 1)}


SOURCES = {"terrain": terrain_facts, "climate": climate_facts, "rivers": osm_rivers, "coast": coast_facts,
           "lakes": lake_facts}


def facts(bbox) -> dict:
    """Every fact about the place. A source that fails leaves its facts out and is listed under "missing"; it never
    fails the others."""
    from analysis.stages import EE_REQUEST_DEADLINE_S, _set_ee_deadline
    _set_ee_deadline(EE_REQUEST_DEADLINE_S * 1000)
    out, missing = {}, []
    with ThreadPoolExecutor(len(SOURCES)) as pool:
        jobs = {k: pool.submit(f, bbox) for k, f in SOURCES.items()}
        for k, j in jobs.items():
            try:
                out.update(j.result())
            except Exception:           # noqa: BLE001  a missing fact is not evidence either way
                missing.append(k)
    for k in list(missing):             # once more on its own: a busy moment, not the place, is the usual cause
        try:
            out.update(SOURCES[k](bbox))
            missing.remove(k)
        except Exception as ex:         # noqa: BLE001
            print(f"  [flood:relevance] {k} facts unavailable: {type(ex).__name__}: {str(ex)[:200]}", flush=True)
    out["missing"] = missing
    return out


# ── 2. which types fit, and how strongly ────────────────────────────────
def _unit(x):
    return float(min(1.0, max(0.0, x)))


def fits(f: dict) -> dict:
    """{type: {"fits": bool, "strength": float}} from the place's facts. A missing fact never passes a check."""
    R = RULES
    g = f.get

    def known(*k):
        return all(g(x) is not None for x in k)
    near_km = min([d for d in (g("river_km"), g("osm_river_km")) if d is not None], default=None)
    near = near_km is not None and near_km <= R["river_km"]
    closeness = _unit(1 - near_km / R["river_km"]) if near else 0.0
    rain = _unit(g("heavy_rain_days") / R["wet_days_full"]) if known("heavy_rain_days") else 0.0
    flat = _unit(1 - g("slope_deg") / R["flat_deg"]) if known("slope_deg") else 0.0
    out = {}
    wet = known("wet_share") and g("wet_share") >= R["river_wet_share"]
    out["fluvial"] = (near and wet, .5 * closeness + .5 * _unit((g("wet_share") or 0) / R["river_wet_full"]))
    rainy = known("heavy_rain_days") and g("heavy_rain_days") >= R["wet_days"]
    flatok = known("slope_deg") and g("slope_deg") <= R["flat_deg"]
    out["waterlogging"] = (flatok and rainy, (flat + rain) / 2)
    built = known("built_share") and g("built_share") >= R["built_share"]
    out["pluvial"] = (flatok and rainy and built, (flat + rain + _unit((g("built_share") or 0) / R["built_full"])) / 3)
    steep = ((known("slope_deg") and g("slope_deg") >= R["steep_deg"])
             or (known("relief_m") and g("relief_m") >= R["relief_m"]))
    stream = known("stream_upa_km2") and g("stream_upa_km2") >= R["flash_upa_km2"]
    out["flash_flood"] = (steep and stream and known("heavy_rain_days") and g("heavy_rain_days") >= R["flash_days"],
                          (_unit((g("relief_m") or 0) / R["relief_full_m"]) + rain) / 2)
    if known("coast_km", "sea_level_m", "lowest_m") and g("coast_km") <= R["sea_km"]:
        above = g("lowest_m") - g("sea_level_m")
        low = _unit((R["coast_low_m"] - above) / R["coast_low_full_m"])
        out["coastal"] = (above <= R["coast_low_m"], (_unit(1 - g("coast_km") / R["sea_km"]) + low) / 2)
    else:
        out["coastal"] = (False, 0.0)
    out["snowmelt_ice_jam"] = (known("snow_months") and g("snow_months") >= R["snow_months"],
                               _unit((g("snow_months") or 0) / R["snow_months_full"]))
    cold = known("coldest_month_c") and g("coldest_month_c") <= R["ice_coldest_c"]
    out["ice_jam"] = (near and cold, (closeness + _unit((g("coldest_month_c") or 0) / R["ice_coldest_full_c"])) / 2)
    lake = g("lake_km")
    out["debris_flow_glof"] = (lake is not None, _unit(1 - lake / g("lake_reach_km")) if lake is not None else 0.0)
    gone = set(f.get("missing") or ())
    return {m: {"fits": bool(ok), "strength": round(float(s), 3), "checked": bool(ok) or not gone & set(NEEDS[m]),
                "facts": {k: f[k] for k in FACTS_OF[m] if f.get(k) is not None}} for m, (ok, s) in out.items()}


def relevance(bbox) -> dict:
    f = facts(bbox)
    return {"facts": f, "types": fits(f)}


def ranked(types: dict) -> list:
    """The types that fit, strongest first (ties in RULES["order"])."""
    ok = [m for m, t in types.items() if t["fits"]]
    return sorted(ok, key=lambda m: (-types[m]["strength"], RULES["order"].index(m)))


# ── 3. levels ───────────────────────────────────────────────────────────
def levels(score, want, ok):
    """NONE / CAN / FIRST for the `ok` cells: two cuts of `score` (higher = floods sooner), each put where the cells
    above it best match `want` (the physical level of each cell, NaN = none). Equal scores are never split, and with
    no cell at a level nothing is coloured at that level, so the order of cells is the method's own."""
    s = np.asarray(score, np.float64)
    ok = np.asarray(ok, bool) & np.isfinite(s)
    out = np.zeros(s.shape, np.uint8)
    if not ok.any():
        return out
    v, p = s[ok], np.nan_to_num(np.asarray(want, np.float64)[ok], nan=0.0)
    order = np.argsort(-v, kind="stable")
    sv = v[order]
    cut = np.r_[True, sv[:-1] > sv[1:], True]       # k cells above a cut: allowed only between different scores
    top = {}
    for lv in (FIRST, CAN):
        y = p[order] >= lv
        hit = np.r_[0, np.cumsum(y)]
        err = np.arange(len(y) + 1) - 2 * hit + y.sum()      # coloured but not at the level + at the level, uncoloured
        top[lv] = int(np.argmin(np.where(cut, err, np.inf)))   # the fewest cells among equal errors
    top[CAN] = max(top[CAN], top[FIRST])
    cls = np.zeros(len(v), np.uint8)
    cls[order[:top[CAN]]] = CAN
    cls[order[:top[FIRST]]] = FIRST
    out[ok] = cls
    return out


@functools.lru_cache(maxsize=1)
def _window(key):
    """Part B's 8 km window around the area (its own reads, cached; the river method has usually just made them) and
    JRC occurrence on it."""
    from validation import inputs as I
    from validation.v30mb import features as F
    g, year = json.loads(key)
    win, mg, cell, dem, upa, fill, order, parent, slope, _ = F._box_inputs(key)
    return {"grid": win, "dem": dem, "upa": upa, "fill": fill, "slope": slope, "jrc": I.jrc(win), "year": year, "box": g}


def window(bbox) -> dict:
    from validation.v30mb import protocol as PB
    lon, lat = _centre(bbox)
    g = G.box_grid(lon, lat, PB.BOX_SIDE_M, PB.CELL_M)
    return _window(json.dumps([g, dt.date.today().year - 1]))


def _above_nearest(dem, mask):
    """Height of each cell above the nearest `mask` cell (that cell's lowest 3 x 3 neighbour: the water, not the
    bank); NaN when there is none."""
    from scipy import ndimage as nd
    if not mask.any():
        return np.full(dem.shape, np.nan)
    low = nd.minimum_filter(np.where(np.isfinite(dem), dem, np.inf), 3)
    _, (r, c) = nd.distance_transform_edt(~mask, return_indices=True)
    return dem - np.where(np.isfinite(low), low, np.nan)[r, c]


def _band(h, first, can):
    return np.where(h < first, FIRST, np.where(h < can, CAN, NONE)).astype(float)


def _measure(module, w):
    """The physical level of every window cell for one type."""
    from scipy import ndimage as nd
    from validation.v30mb import protocol as PB
    R = RULES
    dem, upa = w["dem"], np.nan_to_num(w["upa"], nan=0.0)
    if module in ("fluvial", "snowmelt_ice_jam", "ice_jam"):
        return _band(_above_nearest(dem, upa >= R["river_upa_km2"]), R["river_first_m"], R["river_can_m"])
    if module == "flash_flood":
        return _band(_above_nearest(dem, upa >= PB.CHANNEL_KM2), R["stream_first_m"], R["stream_can_m"])
    if module in ("waterlogging", "pluvial"):
        k = 2 * int(R["low_window_m"] / 2 / w["grid"]["transform"][0]) + 1
        low = dem - nd.minimum_filter(np.where(np.isfinite(dem), dem, np.inf), k)
        can = (w["slope"] <= R["low_flat_deg"]) & (low <= R["low_m"])
        return np.where(w["fill"] - dem >= R["hollow_m"], FIRST, np.where(can, CAN, NONE)).astype(float)
    if module == "coastal":
        from validation.methods import coastal as MC
        from validation.v30mb import features as F
        from validation.v30mb import statics
        level, _, _ = statics.gtsm_max(*_centre_of(w["box"]))
        sea = F.sea_mask(w["grid"])
        z = np.where(sea, np.nan, dem)
        first = MC.connected(z, ~sea, level)
        return np.where(first, FIRST, np.where(MC.connected(z, ~sea, level + R["sea_can_m"]), CAN, NONE)).astype(float)
    raise KeyError(module)


def _centre_of(g):
    lon, lat = G.cell_lonlat(g)
    return float(lon.mean()), float(lat.mean())


def on_grid(a, src, g):
    """`a` on grid `src`, read at the centres of grid `g`'s cells (NaN outside `src`)."""
    from pyproj import Transformer
    lon, lat = G.cell_lonlat(g)
    x, y = Transformer.from_crs(4326, src["crs"], always_xy=True).transform(lon, lat)
    t = src["transform"]
    c, r = np.floor((x - t[2]) / t[0]).astype(int), np.floor((y - t[5]) / t[4]).astype(int)
    H, W = np.shape(a)
    ok = (r >= 0) & (r < H) & (c >= 0) & (c < W)
    out = np.full(np.shape(lon), np.nan)
    out[ok] = np.asarray(a, np.float64)[r[ok], c[ok]]
    return out


def _highest_within(a, src, g):
    """Per cell of grid `g`, the highest value of `a` among the `src` cells whose centres fall in it (NaN if none)."""
    from pyproj import Transformer
    lon, lat = G.cell_lonlat(src)
    x, y = Transformer.from_crs(4326, g["crs"], always_xy=True).transform(lon, lat)
    t = g["transform"]
    c, r = np.floor((x - t[2]) / t[0]).astype(int), np.floor((y - t[5]) / t[4]).astype(int)
    H, W = g["shape"]
    v = np.asarray(a, np.float64)
    ok = (r >= 0) & (r < H) & (c >= 0) & (c < W) & np.isfinite(v)
    out = np.full(H * W, np.nan)
    np.fmax.at(out, (r * W + c)[ok], v[ok])
    return out.reshape(H, W)


def want(module, g, bbox):
    """The physical level of every cell of grid `g` for one type."""
    w = window(bbox)
    m = _measure(module, w)
    if g["transform"][0] >= 2 * w["grid"]["transform"][0]:
        # a 250 m cell's centre almost never lands on a narrow river strip: the cell takes the highest level in it
        return _highest_within(m, w["grid"], g)
    return on_grid(m, w["grid"], g)


def water(g, bbox):
    """(permanent water on grid `g`, whether it is a river): the methods' own permanent-water cut on JRC."""
    w = window(bbox)
    j = on_grid(w["jrc"], w["grid"], g)
    wet = np.nan_to_num(j, nan=0.0) >= RULES["permanent_water_pct"]
    river = on_grid(np.nan_to_num(w["upa"], nan=0.0) >= RULES["river_upa_km2"], w["grid"], g) > 0
    return wet, bool((wet & river).any())


# ── 4. the panel ────────────────────────────────────────────────────────
def same_map(a, b) -> bool:
    """Two maps (classes per picture pixel) agree on RULES["same_map"] of the ground either one marks."""
    on = (a != NONE) | (b != NONE)
    return not on.any() or float((a[on] == b[on]).mean()) >= RULES["same_map"]


COMPASS = ("east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east")


def where(cls, g, bbox, river_name=None, roads=None) -> str | None:
    """One plain sentence: where the area floods first (else where it can flood), from the map. `roads`:
    {"crs", "ways": [(name, line in that crs)]} of the area's named roads."""
    from scipy import ndimage as nd
    lon, lat = G.cell_lonlat(g)
    w, s, e, n = bbox
    inside = (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)
    on = inside & (cls == FIRST)
    if not on.any():
        on = inside & (cls == CAN)
    if not on.any():
        return None
    x, y = float(lon[on].mean()), float(lat[on].mean())
    dx = (x - (w + e) / 2) / max((e - w) / 2, 1e-9)
    dy = (y - (s + n) / 2) / max((n - s) / 2, 1e-9)
    side = ("the middle of the area" if math.hypot(dx, dy) < 0.33
            else f"the {COMPASS[int(((math.degrees(math.atan2(dy, dx)) + 22.5) % 360) // 45)]} side of the area")
    river = river_name or "the river"
    near_m = max(RULES["strip_m"], 1.5 * g["transform"][0])
    strip = (cls == WATER).any() and float(
        (nd.distance_transform_edt(cls != WATER) * g["transform"][0] <= near_m)[on].mean()) >= RULES["strip_share"]
    road = _road_near(x, y, roads)
    if strip and road:
        where_ = f"the strip between {_the(river)} and {road}"
    elif strip:
        where_ = f"the strip along {_the(river)}"
    else:
        where_ = side + (f", near {road}" if road else "")
    return f"Floods first: {where_}." if (cls[inside] == FIRST).any() else f"Can flood: {where_}."


def _the(name):
    return name if name.lower().startswith("the ") else f"the {name}"


def _road_near(lon, lat, roads):
    if not roads or not roads.get("ways"):
        return None
    import shapely
    from pyproj import Transformer
    x, y = Transformer.from_crs(4326, roads["crs"], always_xy=True).transform(lon, lat)
    p = shapely.Point(x, y)
    d, name = min(((line.distance(p), nm) for nm, line in roads["ways"]), key=lambda t: t[0])
    return name if d <= RULES["road_m"] else None
