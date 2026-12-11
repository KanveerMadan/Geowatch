"""
The shipped flood methods on a user's area (FLOOD_FINAL_PLAN.md step 4).

A type is computed only when its signed record (results/<type>.json) passed, with exactly the method that passed:
the candidate for `validated`, plain elevation for `validated_baseline`; and only when it fits the place
(analysis/flood_display.py). Its score is shown as two levels, "Floods first" and "Can flood": cuts of the method's own
order of cells, placed by a physical measure. It isn't a probability, a depth or a forecast.

M6 is a scenario: where water would run if a lake in the GLOF v4.2 database failed. It covers the path length that
was tested and nothing further.

Missing data is never a score: an input that's missing for the area makes the type unavailable there, with the reason.
"""
from __future__ import annotations

import base64
import functools
import io
import json
import math
import os
import threading

import numpy as np

from analysis import contract as C
from analysis import flood_display as D
from analysis import flood_records as R
from analysis.flood_context import SOURCES as X_SOURCES
from validation import grid as G
from validation import protocol as P

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "flood")
COLOURS = {D.FIRST: (215, 48, 39, 190), D.CAN: (253, 174, 97, 165), D.WATER: (49, 130, 189, 200)}
LEGEND = {D.FIRST: "Floods first", D.CAN: "Can flood"}
M6_PATH_CELLS = 535             # the longest path in the M6 test (Gya), 30 m cells
M6_MARGIN_M = 1000.0            # the domain margin of the M6 test
CELL = {"fluvial": 250.0, "flash_flood": 250.0, "snowmelt_ice_jam": 250.0, "ice_jam": 250.0, "coastal": 250.0,
        "pluvial": 30.0, "waterlogging": 30.0}
COAST_BOX_M = 20000.0           # the M5 test's box
METHOD = {
    "elevation": "Lower ground floods sooner (FABDEM elevation, {cell:.0f} m cells). No rain, river or drainage data is used, "
                 "and it doesn't say whether this kind of flood can happen here.",
    "coastal": "Ground that connects to the sea below the area's highest sea level of 2005–2024 (GTSM, {level:.2f} m, "
               "{km:.0f} km away) ranks first, the lowest highest; other ground ranks below it.",
    "waterlogging": "The round-3 waterlogging model (terrain, water history, soil, land cover, canals) at the area's "
                    "wettest 3 days since {y0} ({date}, {mm:.0f} mm).",
    "fluvial_v2": "Low ground, corrected by a model trained on 48 other river floods (height above drainage, distance to "
                  "channels, upstream area, slope, past water, soil clay, built-up share), ranks higher. 250 m cells, "
                  "scored in the 20 km box around the area.",
    "snowmelt_v21": "Low ground, corrected by a model trained on 22 other snowmelt floods (height above drainage, "
                    "distance to channels, upstream area, slope, relief, past water, soil clay, built-up share, snow "
                    "lost upstream in last year's main 14-day melt), ranks higher. 250 m cells, scored in the 20 km box "
                    "around the area.",
    "pluvial_30m": "Low ground, corrected by a model trained at 30 m on 5 other rain floods in built-up areas (height "
                   "above drainage, distance to channels, upstream area, slope, relief, past water, soil clay, built-up "
                   "share, sink depth, flow accumulation), ranks higher. 30 m cells, scored in the 2 km box centred on the "
                   "area.",
    "debris_flow_glof": "If this lake failed, water would run here (LAHARZ section from its volume, down the steepest "
                        "path). Small patches cut off from the path are artefacts of the method.",
}


# FLOOD_30M_B_PLAN.md: the texts of whichever part B method a passed record ships.
METHOD.update({
    "fluvial_30mb_model": "Low ground, corrected by a model trained at 30 m on other river floods (height above "
                          "drainage, distance to channels, upstream area, slope, relief, past water, built-up share, sink "
                          "depth, flow accumulation, upstream area of the nearest channel), ranks higher. 30 m cells, "
                          "scored in the 2 km box centred on the area.",
    "fluvial_30mb_baseline": "Lower ground ranks higher (FABDEM elevation, 30 m cells), scored in the 2 km box centred "
                             "on the area. No rain, river or drainage data is used, and it doesn't say "
                             "whether this kind of flood can happen here.",
    "flash_flood_30mb_model": "Low ground, corrected by a model trained at 30 m on other flash floods (height above "
                              "drainage, distance to channels, upstream area, slope, relief, past water, built-up share, "
                              "sink depth, flow accumulation, stream power, upstream slope, the highest 3-hour rain on "
                              "record), ranks higher. 30 m "
                              "cells, scored in the 2 km box centred on the area.",
    "flash_flood_30mb_baseline": "Lower ground ranks higher (FABDEM elevation, 30 m cells), scored in the 2 km box "
                                 "centred on the area. No rain, river or drainage data is used, and it "
                                 "doesn't say whether this kind of flood can happen here.",
    "coastal_30mb_model": "Ground that connects to the sea below the area's highest sea level of 2005–2024 (GTSM), "
                          "corrected by a model trained at 30 m on other coastal floods (distance to the coast, height "
                          "below that sea level, connection to the sea, height above drainage, slope, relief, past water, "
                          "built-up share, sink depth, flow accumulation), ranks "
                          "higher. 30 m cells, scored in the 2 km box centred on the area.",
    "coastal_30mb_baseline": "Ground that connects to the sea below the area's highest sea level of 2005–2024 (GTSM) "
                             "ranks first, the lowest highest; other ground ranks below it. 30 m cells, scored in the "
                             "2 km box centred on the area.",
})
_TERRAIN = ["FABDEM v1-2 elevation", "MERIT Hydro", "JRC Global Surface Water 1.4"]
SOURCES_30MB = {
    "fluvial": ["frozen part B river model (validation/v30mb/models/fluvial.npz)", *_TERRAIN, "GHSL built-up"],
    "flash_flood": ["frozen part B flash flood model (validation/v30mb/models/flash_flood.npz)", *_TERRAIN,
                    "GHSL built-up", "IMERG V07"],
    "coastal": ["frozen part B coastal model (validation/v30mb/models/coastal.npz)", *_TERRAIN, "GHSL built-up",
                "GTSM v3 ERA5 reanalysis, daily maximum total water level 2005–2024 (Copernicus CDS)",
                "Natural Earth coastline"],
    "fluvial_baseline": _TERRAIN, "flash_flood_baseline": _TERRAIN,
    "coastal_baseline": [*_TERRAIN, "GTSM v3 ERA5 reanalysis, daily maximum total water level 2005–2024 (Copernicus CDS)",
                         "Natural Earth coastline"],
}


class Missing(RuntimeError):
    """A required input is missing for the area."""


class NotApplicable(RuntimeError):
    """The type cannot occur in the form that was tested (no sea, no lake upstream)."""


# ── pieces ──────────────────────────────────────────────────────────────
def grid_for(bbox, cell_m) -> dict:
    """UTM grid of `cell_m` cells covering the box."""
    from pyproj import Transformer
    w, s, e, n = bbox
    crs = G.utm_crs((w + e) / 2, (s + n) / 2)
    x, y = Transformer.from_crs(4326, crs, always_xy=True).transform([w, e, w, e], [s, s, n, n])
    x0, y1 = math.floor(min(x) / cell_m) * cell_m, math.ceil(max(y) / cell_m) * cell_m
    return {"crs": crs, "transform": [cell_m, 0.0, x0, 0.0, -cell_m, y1],
            "shape": [int(math.ceil((y1 - min(y)) / cell_m)), int(math.ceil((max(x) - x0) / cell_m))]}


def inside(g, bbox):
    lon, lat = G.cell_lonlat(g)
    w, s, e, n = bbox
    return (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)


def picture(cls, g, bbox, width=512):
    """(the classes as a Web Mercator PNG of the box, a data URI; the classes per pixel). No data is transparent."""
    from PIL import Image
    from pyproj import Transformer
    w, s, e, n = bbox
    m = Transformer.from_crs(4326, 3857, always_xy=True).transform
    (x0, y0), (x1, y1) = m(w, s), m(e, n)
    W = width
    H = max(1, min(2 * width, int(round(width * (y1 - y0) / (x1 - x0)))))
    xx, yy = np.meshgrid(x0 + (np.arange(W) + .5) * (x1 - x0) / W, y1 - (np.arange(H) + .5) * (y1 - y0) / H)
    ux, uy = Transformer.from_crs(3857, g["crs"], always_xy=True).transform(xx, yy)
    t = g["transform"]
    c, r = np.floor((ux - t[2]) / t[0]).astype(int), np.floor((uy - t[5]) / t[4]).astype(int)
    ok = (r >= 0) & (r < g["shape"][0]) & (c >= 0) & (c < g["shape"][1])
    k = np.zeros((H, W), np.uint8)
    k[ok] = cls[r[ok], c[ok]]
    rgba = np.zeros((H, W, 4), np.uint8)
    for v, col in COLOURS.items():
        rgba[k == v] = col
    buf = io.BytesIO()
    Image.fromarray(rgba).save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(), k


def drawn(cls, g, bbox, river) -> dict:
    """The map of a type: its levels and the water already there, with a legend in plain words."""
    png, px = picture(cls, g, bbox)
    legend = [{"label": LEGEND[v], "rgba": COLOURS[v]} for v in (D.FIRST, D.CAN)]
    if (cls == D.WATER).any():
        legend.append({"label": "River" if river else "Water", "rgba": COLOURS[D.WATER]})
    return {"map": {"bbox": list(bbox), "png": png, "legend": legend}, "_cls": cls, "_grid": g, "_px": px}


def ranking(module, score, g, bbox, keep, cell_m, method, sources, **extra) -> dict:
    """The method's own score on the area as levels (analysis/flood_display.py), permanent water drawn as water."""
    mask = inside(g, bbox)
    ok = mask & keep & np.isfinite(np.asarray(score, np.float64))
    if not ok.any():
        raise Missing("no cell of the area has every input")
    cls = D.levels(score, D.want(module, g, bbox), ok)
    wet, river = D.water(g, bbox)
    cls[mask & wet & ~ok] = D.WATER
    n = int(ok.sum())
    return {"value": {"kind": "levels", "cells": n, "cell_m": cell_m, "first_cells": int((cls == D.FIRST).sum()),
                      "can_cells": int((cls == D.CAN).sum())},
            "observed": n / max(1, int(mask.sum())), "method": method, "sources": sources,
            **drawn(cls, g, bbox, river), **extra}


def dry_land(g, land):
    """Cells that are not permanent water; a cell whose water record can't be read is not ranked."""
    from validation import inputs as I
    j = I.jrc(g)
    return land & np.isfinite(j) & (np.nan_to_num(j, nan=100.0) < P.JRC_PERMANENT_PCT)


# ── the methods that passed ─────────────────────────────────────────────
def terrain(bbox, cell_m):
    from validation import inputs as I
    g = grid_for(bbox, cell_m)
    t = I.terrain(g)
    return g, t, dry_land(g, np.asarray(t["land"], bool))


def by_elevation(bbox, cell_m, shared=None, module="fluvial") -> dict:
    from validation.methods.common import baseline
    g, t, keep = (shared or terrain)(bbox, cell_m)
    return ranking(module, baseline(t), g, bbox, keep, cell_m, METHOD["elevation"].format(cell=cell_m),
                   ["FABDEM v1-2 elevation", "MERIT Hydro land mask", "JRC Global Surface Water 1.4"])


@functools.lru_cache(maxsize=1)
def sea_levels():
    z = np.load(os.path.join(DATA, "gtsm_max_2005_2024.npz"), allow_pickle=False)
    return z["lon"].astype(float), z["lat"].astype(float), z["level_m"].astype(float)


def sea_level(lon, lat) -> dict:
    x, y, v = sea_levels()
    km = 111.32 * np.hypot(((x - lon + 180) % 360 - 180) * math.cos(math.radians(lat)), y - lat)
    i = int(np.argmin(km))
    if not np.isfinite(v[i]):
        raise Missing("no valid sea level at the nearest GTSM point")
    return {"level_m": float(v[i]), "km": float(km[i])}


def coastal(bbox) -> dict:
    from validation import inputs as I
    from validation.methods import coastal as M
    w, s, e, n = bbox
    lon, lat = (w + e) / 2, (s + n) / 2
    g = G.box_grid(lon, lat, COAST_BOX_M, CELL["coastal"])
    t = I.terrain(g)
    land = np.asarray(t["land"], bool)
    if not land.any():
        raise NotApplicable("the area has no land")
    if land.all():
        raise NotApplicable("there is no sea within the 20 km box around the area")
    lv = sea_level(lon, lat)
    sc = M.candidate({"elevation_m": t["elevation_m"], "land": land, "water_level_m": lv["level_m"]})
    return ranking("coastal", sc, g, bbox, dry_land(g, land), CELL["coastal"],
                   METHOD["coastal"].format(level=lv["level_m"], km=lv["km"]),
                   ["FABDEM v1-2 elevation", "MERIT Hydro land mask", "JRC Global Surface Water 1.4",
                    "GTSM v3 ERA5 reanalysis, daily maximum total water level 2005–2024 (Copernicus CDS)"],
                   event=lv)


_STARTED = {}


def _start(key, fn, *args):
    """Run fn(*args) in the background; _take(key, ...) waits for it."""
    from analysis.stages import EE_REQUEST_DEADLINE_S, _set_ee_deadline
    box, done = {}, threading.Event()

    def work():
        _set_ee_deadline(EE_REQUEST_DEADLINE_S * 1000)
        try:
            box["value"] = fn(*args)
        except BaseException as ex:             # noqa: BLE001  raised again by the stage
            box["error"] = ex
        done.set()
    _STARTED[key] = (box, done)
    threading.Thread(target=work, daemon=True, name=f"flood:{key[0]}:reads").start()


def _take(key, fn, *args):
    """What _start(key, fn, *args) computed, once it's done; fn(*args) now when nothing was started."""
    if key not in _STARTED:
        return fn(*args)
    box, done = _STARTED.pop(key)
    done.wait()
    if "error" in box:
        raise box["error"]
    return box["value"]


def prefetch(bbox, root=None, reads=("imerg", "waterlogging_rain", "waterlogging")):
    """Start the slow reads of the shipped types in the background: flash's IMERG record (one request), M3's rain
    reads (Earth Engine time, little memory) and the rest of M3's inputs (arrays, so the run starts them after its
    memory peak). Their stages for the same area wait for them."""
    from susceptibility import waterlogging_r3 as W
    from validation.v30mb import statics
    w, s, e, n = bbox
    lon, lat = (w + e) / 2, (s + n) / 2
    rec = R.load("waterlogging", root)
    if rec is not None and rec["outcome"] == R.VALIDATED:
        if "waterlogging_rain" in reads:
            _start(("waterlogging_rain", tuple(bbox)), W.rain_reads, lon, lat)
        if "waterlogging" in reads:
            _start(("waterlogging", tuple(bbox)), _m3, bbox)
    rec = R.load("flash_flood", root)
    if "imerg" in reads and rec is not None and rec["outcome"] in (R.VALIDATED, R.BASELINE) and R.is_v30mb(rec) \
            and R.ships(rec) == "model":
        _start(("imerg", tuple(bbox)), statics.imerg_point, lon, lat)


def _m3(bbox):
    from susceptibility import waterlogging_r3 as W
    w, s, e, n = bbox
    lon, lat = (w + e) / 2, (s + n) / 2
    return W.area_score(lon, lat, rain=lambda: _take(("waterlogging_rain", tuple(bbox)), W.rain_reads, lon, lat))


def _scored(bbox):
    return _take(("waterlogging", tuple(bbox)), _m3, bbox)


def waterlogging(bbox) -> dict:
    from susceptibility import waterlogging_r3 as W
    try:
        a = _scored(bbox)
    except W.Missing as ex:
        raise Missing(str(ex)) from ex
    g = a["grid"]
    if not inside(g, bbox).any():
        raise Missing("the area is outside the 8 km box the model scores")
    j = a["jrc_pct"]
    keep = np.isfinite(j) & (np.nan_to_num(j, nan=100.0) < P.JRC_PERMANENT_PCT)
    ev = a["event"]
    return ranking("waterlogging", a["score"], g, bbox, keep, CELL["waterlogging"],
                   METHOD["waterlogging"].format(y0=ev["years"][0], date=ev["date"], mm=ev["mm"]),
                   ["frozen round-3 model anc_elev_lgbm_wl", "Copernicus DEM GLO-30", "HydroSHEDS", "JRC Global Surface Water 1.4",
                    "Sentinel-1", "Sentinel-2", "ESA WorldCover", "GHSL", "SoilGrids", "CHIRPS", "IMERG V07", "ERA5-Land",
                    "OpenStreetMap"], event=ev)


@functools.lru_cache(maxsize=1)
def lakes() -> list:
    return json.load(open(os.path.join(DATA, "glof_lakes_v42.json"), encoding="utf-8"))["lakes"]


def lake_volume(k):
    """(m3, rule): the published flood volume, else area-volume scaling; (None, reason) when neither is published."""
    from validation.methods.debris_flow_glof import area_volume
    if k["v0_m3"]:
        return k["v0_m3"], "published flood volume (GLOF v4.2)"
    if k["area_m2"]:
        return area_volume(k["area_m2"]), "area-volume scaling of the published lake area (Huggel et al. 2002)"
    return None, "no published volume or area"


def _gap_m(lake, bbox):
    from pyproj import Geod
    w, s, e, n = bbox
    return Geod(ellps="WGS84").inv(lake["lon"], lake["lat"], min(max(lake["lon"], w), e), min(max(lake["lat"], s), n))[2]


def corridor(lake, bbox):
    """(grid, corridor on it) of one lake, along at most the tested path length; None when it doesn't reach the area."""
    from pyproj import Transformer
    from validation import inputs as I
    from validation.methods import common
    from validation.methods import debris_flow_glof as M
    v, _ = lake_volume(lake)
    w, s, e, n = bbox
    crs = G.utm_crs(lake["lon"], lake["lat"])
    f = Transformer.from_crs(4326, crs, always_xy=True).transform
    x, y = f([w, e, w, e, lake["lon"]], [s, s, n, n, lake["lat"]])
    m = M6_MARGIN_M
    x0, y1 = math.floor((min(x) - m) / 30) * 30.0, math.ceil((max(y) + m) / 30) * 30.0
    g = {"crs": crs, "transform": [30.0, 0.0, x0, 0.0, -30.0, y1],
         "shape": [int(math.ceil((y1 - min(y) + m) / 30)), int(math.ceil((max(x) + m - x0) / 30))]}
    el = I.ranged(I.pixels(I.fabdem().select(0).rename("e").toFloat(), g, "fabdem")["e"], "elevation_m")
    c, r = int((x[-1] - x0) // 30), int((y1 - y[-1]) // 30)
    if not np.isfinite(el[r, c]):
        raise Missing(f"no elevation at {lake['name']}")
    path = common.steepest_path(el, (r, c))[:M6_PATH_CELLS]
    sc = M.laharz_on_path(el, path, v)
    if sc is None:
        raise Missing(f"no path from {lake['name']}")
    on = np.nan_to_num(sc, nan=-1.0) > 0
    # cells whose nearest path cell is where the tested length ended belong to ground beyond it
    if len(path) == M6_PATH_CELLS:
        from scipy.ndimage import distance_transform_edt
        tr = np.zeros(el.shape, bool)
        tr[tuple(np.array(path).T)] = True
        _, (ri, ci) = distance_transform_edt(~tr, return_indices=True)
        on &= ~((ri == path[-1][0]) & (ci == path[-1][1]))
    a = inside(g, bbox)
    return (g, on, el) if (on & a).any() else (g, None, el)


def glof(bbox) -> dict:
    reach = M6_PATH_CELLS * 30.0 * math.sqrt(2)
    near = sorted(((d, k) for k in lakes() if (d := _gap_m(k, bbox)) <= reach), key=lambda t: t[0])
    if not near:
        raise NotApplicable("no lake in the GLOF v4.2 database within the path length the method covers "
                            f"({reach / 1000:.0f} km)")
    hit, unknown = [], []
    gb = grid_for(bbox, 30.0)
    lon, lat = G.cell_lonlat(gb)
    total = np.zeros(gb["shape"], bool)
    from pyproj import Transformer
    for d, k in near:
        v, why = lake_volume(k)
        if v is None:
            unknown.append(k["name"])
            continue
        g, on, _ = corridor(k, bbox)
        if on is None:
            continue
        x, y = Transformer.from_crs(4326, g["crs"], always_xy=True).transform(lon, lat)
        t = g["transform"]
        c, r = np.floor((x - t[2]) / 30).astype(int), np.floor((t[5] - y) / 30).astype(int)
        ok = (r >= 0) & (r < on.shape[0]) & (c >= 0) & (c < on.shape[1])
        total[ok] |= on[r[ok], c[ok]]
        hit.append({"name": k["name"], "country": k["country"], "lon": k["lon"], "lat": k["lat"], "volume_m3": round(v),
                    "volume_rule": why, "km": round(d / 1000, 1)})
    if not hit:
        if unknown:
            raise Missing("lakes nearby have no published volume or area: " + ", ".join(sorted(set(unknown))[:5]))
        raise NotApplicable("no corridor from a lake in the GLOF v4.2 database reaches the area within the path "
                            "length the method covers")
    a = inside(gb, bbox)
    cls = np.where(total & a, D.FIRST, D.NONE).astype(np.uint8)
    wet, river = D.water(gb, bbox)
    cls[a & wet & ~total] = D.WATER
    return {"value": {"kind": "scenario", "lakes": len(hit), "cells": int((cls == D.FIRST).sum()), "cell_m": 30.0},
            "observed": 1.0, "method": METHOD["debris_flow_glof"], "lakes": hit,
            "lakes_without_volume": sorted(set(unknown)),
            "sources": ["GLOF database v4.2 (CC BY 4.0)", "FABDEM v1-2 elevation"], **drawn(cls, gb, bbox, river)}


def river_v2(bbox) -> dict:
    """M1 as validated under FLOOD_V2_PLAN.md (results_v2/fluvial.json): elevation plus the frozen correction."""
    from validation.v2 import area as V2
    try:
        g, sc, ok = V2.area_score("fluvial", bbox)
    except V2.Missing as ex:
        raise Missing(str(ex)) from ex
    return ranking("fluvial", sc, g, bbox, ok, CELL["fluvial"], METHOD["fluvial_v2"],
                   ["frozen v2 river model (validation/v2/models/fluvial.npz)", "FABDEM v1-2 elevation", "MERIT Hydro",
                    "JRC Global Surface Water 1.4", "SoilGrids 2.0 clay", "Dynamic World V1"])


def snowmelt_v21(bbox) -> dict:
    """M8 snowmelt as validated under FLOOD_V21_PLAN.md (results_v21/snowmelt.json): elevation plus the frozen
    correction."""
    from validation.v21 import area as V21
    try:
        g, sc, ok = V21.area_score("snowmelt", bbox)
    except V21.Missing as ex:
        raise Missing(str(ex)) from ex
    return ranking("snowmelt_ice_jam", sc, g, bbox, ok, CELL["snowmelt_ice_jam"], METHOD["snowmelt_v21"],
                   ["frozen v2.1 snowmelt model (validation/v21/models/snowmelt.npz)", "FABDEM v1-2 elevation",
                    "MERIT Hydro", "HydroSHEDS", "JRC Global Surface Water 1.4", "SoilGrids 2.0 clay", "GHSL GHS-BUILT-S",
                    "ERA5-Land"])


# ── every type, as contract outputs ─────────────────────────────────────
def rain_30m(bbox) -> dict:
    """M2 as validated under FLOOD_30M_PLAN.md (results_30m/pluvial.json): elevation plus the frozen 30 m correction,
    on the 2 km box centred on the area (validation/v30m/area.py)."""
    from validation.v30m import area as V30
    try:
        g, sc, ok = V30.area_score("pluvial", bbox)
    except V30.Missing as ex:
        raise Missing(str(ex)) from ex
    return ranking("pluvial", sc, g, bbox, ok, CELL["pluvial"], METHOD["pluvial_30m"],
                   ["frozen 30 m rain model (validation/v30m/models/pluvial.npz)", "FABDEM v1-2 elevation", "MERIT Hydro",
                    "JRC Global Surface Water", "SoilGrids clay", "GHSL built-up"])


COASTLINE_ZIP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "flood",
                             "ne_10m_coastline.zip")


@functools.lru_cache(maxsize=1)
def _coastline():
    """The Natural Earth 10 m coastline that part B was tested with (same file), from the app's data folder."""
    import pyogrio
    return pyogrio.read_dataframe(f"/vsizip/{COASTLINE_ZIP}")


def sea_near(bbox) -> bool:
    """Whether part B's coastal window (the 2 km box plus its 3 km margin) holds sea: the same sea mask it uses."""
    from validation.v21 import features as F21
    from validation.v30mb import features as FB
    from validation.v30mb import protocol as PB
    w, s, e, n = bbox
    win, _, _ = F21.fine_grid(G.box_grid((w + e) / 2, (s + n) / 2, PB.BOX_SIDE_M, PB.CELL_M))
    return bool(FB.sea_mask(win).any())


def part_b(module, bbox, ship) -> dict:
    """A type that passed under FLOOD_30M_B_PLAN.md (results_30m_b/<type>.json), on the 2 km box centred on the area
    as in its test: the frozen model, or its baseline when that is what the record ships."""
    from validation.v30mb import area as VB
    from validation.v30mb import typing3
    typing3.coastline = _coastline     # the research cache path does not exist on the server; same file, app copy
    from validation.v30mb import statics
    try:
        early = {"imerg_point": lambda lon, lat: _take(("imerg", tuple(bbox)), statics.imerg_point, lon, lat)}
        g, sc, ok, base = VB.area_score(module, bbox, **(early if module == "flash_flood" else {}))
    except VB.Missing as ex:
        if module == "coastal" and not sea_near(bbox):
            raise NotApplicable("there is no sea within the 8 km window around the area") from ex
        raise Missing(str(ex)) from ex
    return ranking(module, sc if ship == "model" else base, g, bbox, ok, 30.0, METHOD[f"{module}_30mb_{ship}"],
                   SOURCES_30MB[module] if ship == "model" else SOURCES_30MB[f"{module}_baseline"])


CANDIDATE = {"coastal": coastal, "waterlogging": waterlogging, "debris_flow_glof": glof, "fluvial": river_v2,
             "snowmelt_ice_jam": snowmelt_v21, "pluvial": rain_30m}


def compute(module, rec, bbox, shared=None) -> dict:
    """The shipped method of a passed type: the model, or the baseline when the record ships the baseline."""
    if R.is_v30mb(rec):
        return part_b(module, bbox, R.ships(rec))
    if R.ships(rec) == "baseline":
        return by_elevation(bbox, CELL[module], shared, module)
    if module not in CANDIDATE:
        raise Missing("the method that passed is not in the app")
    return CANDIDATE[module](bbox)


def context(module, bbox, terrain_250):
    """The M7 or M11 note (analysis/flood_context.py): text or None."""
    from analysis import flood_context as X
    return X.dam(bbox) if module == "embankment_dam_breach" else X.tsunami(bbox, terrain_250)


def outputs(bbox, mv, stage, root=None, roads=None) -> dict:
    """Every flood type of one area. `stage(key, fn, *args)` runs a step with its time limit and records it. `roads`:
    the area's named roads, for saying where it floods first (flood_display.where)."""
    out = R.outputs(mv, root)
    pl = stage("flood:relevance", lambda: D.relevance(bbox))
    place = pl["value"]["types"] if pl["status"] == "ok" else None
    facts = pl["value"]["facts"] if place else {}
    cache, shown = {}, {}

    def shared(b, cell):
        if cell not in cache:
            cache[cell] = terrain(b, cell)
        return cache[cell]
    for m, first in list(out.items()):
        rec = R.load(R.record_name(m), root)
        if m in R.CONTEXT or rec is None or rec["outcome"] not in (R.VALIDATED, R.BASELINE):
            continue
        base = dict(flood_type=first["flood_type"], tier=None, offered=True, record=R.summary(rec, root))
        fit = place[m] if place and place[m]["checked"] else None
        if fit is None or not fit["fits"]:
            out[m] = C.absent("not_applicable" if fit else "unavailable",
                              reason="it doesn't fit this place" if fit else "the place could not be checked",
                              validation_status=R.UNAVAILABLE, data_sources=["none: no score is computed for this area"],
                              model_version=mv, spatial=False, place=fit, **base)
            continue

        def work(m=m, rec=rec):
            try:
                return compute(m, rec, bbox, shared)
            except (Missing, NotApplicable) as ex:
                return {"absent": "not_applicable" if isinstance(ex, NotApplicable) else "unavailable", "reason": str(ex)}
        o = stage(f"flood:{m}", work)
        v = o["value"] if o["status"] == "ok" else None
        if v is None or "absent" in v:
            why = v["reason"] if v else ("an input took too long to read" if o["status"] == "timeout"
                                         else "still being computed" if o["status"] == "pending"
                                         else "an input could not be read")
            out[m] = C.absent(v["absent"] if v else "unavailable", reason=why, validation_status=R.UNAVAILABLE,
                              data_sources=["none: no score is computed for this area"], model_version=mv,
                              spatial=False, place=fit, **base)
            continue
        extra = {k: v[k] for k in ("method", "map", "event", "lakes", "lakes_without_volume") if k in v}
        out[m] = C.output(v["value"], validation_status=rec["outcome"],
                          coverage=C.coverage(min(1.0, v["observed"]), "share of the area's cells that could be ranked"),
                          data_sources=v["sources"], model_version=mv, spatial=True, place=dict(fit), **extra, **base)
        shown[m] = v
    # the panel: the strongest evidence first, of the types whose map marks some ground; where each floods first;
    # maps that agree are one option
    order = [m for m in D.ranked(place or {}) if m in shown and np.isin(shown[m]["_cls"], (D.FIRST, D.CAN)).any()]
    for i, m in enumerate(order):
        v = shown[m]
        out[m]["place"]["rank"] = i + 1
        out[m]["where"] = D.where(v["_cls"], v["_grid"], bbox, facts.get("river_name"), roads)
        out[m]["same_map_as"] = [x for x in order if x != m and D.same_map(v["_px"], shown[x]["_px"])]
    for m in R.CONTEXT:        # one stage each: the dam note's OpenStreetMap look-up can fail on its own
        o = stage(f"flood:context:{m}", lambda m=m: context(m, bbox, lambda b: shared(b, 250.0)))
        if o["status"] == "ok":
            out[m]["context"] = o["value"]
            out[m]["data_sources"] = X_SOURCES[m]
        elif o["status"] != "pending":
            out[m]["reason"] = f"{R.CONTEXT_REASON}; it could not be checked here"
    return out
