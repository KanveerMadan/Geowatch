"""
Amendment 2 §3 features, natively at 30 m, for one 2 km box, computed on the box plus part A's 3 km margin (an 8 km
window) and cut to the box; plus the box's label masks and baseline inputs. A feature that could not be read is NaN
and the cell is unavailable; nothing is filled. Cached in ~/.cache/geowatch/validation_30m_b/features/<type>/.

Common (part A's rain set without clay): HAND (min = mean at 30 m), distance to a MERIT channel, log upstream area,
slope, relief (3 x 3), past water (JRC, up to the year before), built-up (GHSL), sink depth, log flow accumulation.
Extras (protocol CHOICE for each): river log upstream area of the nearest channel; coastal distance to Natural Earth's
coastline, GTSM highest level 2005-2024 minus elevation, sea-connected flag; flash stream power, mean upstream slope,
IMERG maximum 3-hour rain on record.
Baselines: elevation (river, flash); the sea-connection score (coastal: v1's method with the event's GTSM water
level, run on the window and cut to the box).

    python -m validation.v30mb.features <type> train|test
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import json
import os
import sys

import numpy as np

from validation.v2 import hydro
from validation.v21 import features as F21
from validation.v30m import features as FA
from validation.v30m import split as SA
from validation.v30mb import protocol as P


def label_masks(b):
    from validation.v30mb import labels as L
    ev = b["box"].split("#")[0]
    _, boxes = L.load(ev)
    m, f, o, pl = next(x for x in boxes if x[0]["box"] == b["box"])
    if m["label_sha256"] != b["label_sha256"]:
        raise RuntimeError(f"{b['box']}: label differs from the manifest")
    jrc, land = SA.box_inputs(m)
    perm = pl | (np.nan_to_num(jrc, nan=100.0) >= P.JRC_PERMANENT_PCT)
    obsland = o & land & ~perm
    return f & obsland, obsland & ~f, obsland


def ee_cell(g, year):
    """v2.1's scoring-grid layers without clay: channel distance, past water, GHSL built-up."""
    import ee
    from validation import inputs as I
    from validation.v21 import protocol as Q
    out = {}
    m = ee.Image(Q.P1.MERIT)
    mp = m.projection()
    ch = m.select("upa").gte(Q.CHANNEL_KM2).unmask(0)
    dist = ch.fastDistanceTransform(256, "pixels", "squared_euclidean").sqrt() \
        .multiply(ee.Image.pixelArea().sqrt()).reproject(mp)
    out["chan_dist_m"] = I.pixels(F21._down(dist.rename("v"), mp, g).toFloat(), g, "channel distance")["v"]
    last = min(year - 1, Q.JRC_LAST_YEAR) if hasattr(Q, "JRC_LAST_YEAR") else year - 1
    jc = ee.ImageCollection(Q.JRC_MONTHLY).filterDate(f"{Q.JRC_FIRST_YEAR}-01-01", f"{last + 1}-01-01").select("water")
    jp = ee.Image(ee.ImageCollection(Q.JRC_MONTHLY).first()).projection()
    w = jc.map(lambda i: i.unmask(0))
    seen = w.map(lambda i: i.gt(0)).sum()
    wet = w.map(lambda i: i.eq(2)).sum()
    frac = wet.divide(seen).updateMask(seen.gte(Q.JRC_MIN_MONTHS))
    out["past_water"] = I.pixels(F21._down(frac.rename("v"), jp, g).toFloat(), g, "past water")["v"]
    ep = Q.ghsl_epoch(year)
    if ep is None:
        out["built"] = np.full(tuple(g["shape"]), np.nan)
    else:
        gh = ee.Image(f"{Q.GHSL}/{ep}").select("built_surface")
        out["built"] = I.pixels(F21._down(gh.divide(Q.GHSL_CELL_M2).rename("v"), gh.projection(), g).toFloat(), g,
                                "ghsl built")["v"]
    for k, (lo, hi) in {"chan_dist_m": (0, 1e6), "past_water": (0, 1), "built": (0, 1)}.items():
        v = out[k]
        with np.errstate(invalid="ignore"):
            out[k] = np.where(np.isfinite(v) & (v >= lo) & (v <= hi), v, np.nan)
    return out


def upstream_mean(values, order, rcv):
    """D8 upstream mean (the cell included) of `values` within the window; NaN cells add nothing."""
    v = np.nan_to_num(values.ravel(), nan=0.0).astype(np.float64).copy()
    n = np.isfinite(values.ravel()).astype(np.float64)
    for k in order[::-1]:
        t = rcv[k]
        if t >= 0:
            v[t] += v[k]
            n[t] += n[k]
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.where(n > 0, v / n, np.nan)
    out[~np.isfinite(values.ravel())] = np.nan
    return out.reshape(values.shape)


def sea_mask(win):
    """MERIT no-data cells connected to the window edge (the sea; inland gaps are not). Earth Engine's FABDEM has
    values over the sea, so its no-data cannot mark it; MERIT's land mask is the one part A uses (inputs.terrain)."""
    import ee
    from scipy import ndimage as nd
    from validation import inputs as I
    elv = I.pixels(ee.Image(F21.P1.MERIT).select("elv").rename("e").toFloat(), win, "merit sea mask")["e"]
    nan = ~np.isfinite(np.asarray(elv, np.float64))
    lab, _ = nd.label(nan, structure=np.ones((3, 3)))
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    return np.isin(lab, list(edge))


def coast_distance(g, H, W):
    """Distance (m) from each box cell to Natural Earth's coastline."""
    import shapely
    from pyproj import Transformer
    from shapely.ops import transform
    from validation import grid as G
    from validation.v30mb import typing3
    coast = typing3.coastline()
    lon, lat = G.cell_lonlat(g)
    c = shapely.Point(float(lon.mean()), float(lat.mean()))
    tree = shapely.STRtree(coast.geometry.values)
    k = tree.nearest(c)
    d0 = coast.geometry.values[k].distance(c)
    near = coast.geometry.values[tree.query(c.buffer(d0 + 0.5))]
    to_u = Transformer.from_crs(4326, g["crs"], always_xy=True).transform
    lines = shapely.union_all([transform(to_u, x) for x in near])
    a, _, x0, _, e, y1 = g["transform"]
    xs, ys = np.meshgrid(x0 + (np.arange(W) + 0.5) * a, y1 + (np.arange(H) + 0.5) * e)
    return shapely.distance(lines, shapely.points(xs.ravel(), ys.ravel())).reshape(H, W)


@functools.lru_cache(maxsize=1)
def _box_inputs(key):
    """The inputs every type reads on one box grid and year, read once: the app scores river, flash and coastal on
    the same box in one job. Callers must not change the arrays in place."""
    from validation.methods.common import log_area
    g, year = json.loads(key)
    H, W = g["shape"]
    win, k, mg = F21.fine_grid(g)
    assert k == 1
    cell = win["transform"][0]
    dem_w, upa_w = F21.ee_fine(win)
    hand_w, acc_w = hydro.hand(dem_w, upa_w, cell, P.CHANNEL_KM2)
    fill, order, parent = hydro.flood(dem_w)
    cut = lambda a: np.asarray(a, np.float64)[mg:mg + H, mg:mg + W]      # noqa: E731
    sl_w = F21.slope_deg(dem_w, cell)
    f = {"elevation_m": cut(dem_w), "hand_min": cut(hand_w), "hand_mean": cut(hand_w), "slope_mean": cut(sl_w),
         "relief_m": cut(FA.relief3(dem_w)), "log_upa": log_area(cut(upa_w)), "sink_depth_m": cut(fill - dem_w),
         "log_flowacc": log_area(cut(acc_w))}
    f.update(ee_cell(g, year))
    return win, mg, cell, dem_w, upa_w, fill, order, parent, sl_w, f


def compute(ty, b, rec, level=None, imerg=None):
    """level / imerg: the app's fixed inputs for a place with no event (area.py); None in validation."""
    from validation.methods import coastal as MC
    from validation.methods.common import log_area
    from validation.v30mb import statics
    g = FA.box_grid(b)
    H, W = g["shape"]
    year = int(rec["date"][0][:4])
    win, mg, cell, dem_w, upa_w, fill, order, parent, sl_w, shared = _box_inputs(json.dumps([g, year]))
    cut = lambda a: np.asarray(a, np.float64)[mg:mg + H, mg:mg + W]      # noqa: E731
    f = dict(shared)
    dem = f["elevation_m"]
    lon_c, lat_c = FA.G_centre(g)
    if ty == "fluvial":
        from scipy import ndimage as nd
        ch = np.isfinite(upa_w) & (upa_w >= P.CHANNEL_KM2)
        if ch.any():
            _, (ri, ci) = nd.distance_transform_edt(~ch, return_indices=True)
            f["log_upa_channel"] = log_area(cut(upa_w[ri, ci]))
        else:
            f["log_upa_channel"] = np.full((H, W), np.nan)
    elif ty == "flash_flood":
        rcv = hydro.receivers(fill, parent, cell)
        f["stream_power"] = f["log_upa"] * f["slope_mean"]
        f["upstream_slope_mean"] = cut(upstream_mean(sl_w, order, rcv))
        v = statics.imerg_max(lon_c, lat_c) if imerg is None else imerg
        f["imerg_max3h_mm"] = np.full((H, W), np.nan if v is None else v)
    elif ty == "coastal":
        from validation import inputs as I
        f["coast_dist_m"] = coast_distance(g, H, W)
        hi, _, _ = statics.gtsm_max(lon_c, lat_c)
        sea = sea_mask(win)
        if hi is None:
            f["gtsm_max_minus_elev_m"] = np.full((H, W), np.nan)
            f["sea_connected"] = np.full((H, W), np.nan)
        else:
            f["gtsm_max_minus_elev_m"] = hi - dem
            con = MC.connected(np.where(sea, np.nan, dem_w), ~sea, hi)
            f["sea_connected"] = np.where(np.isfinite(dem), cut(con).astype(np.float64), np.nan)
        if level is None:
            lv = I.event_water_level(lon_c, lat_c, {"began": rec["date"][0], "ended": rec["date"][1]})
            lev = np.nan if lv is None else lv["level_m"]
        else:
            lev = level
        s = MC.candidate({"elevation_m": np.where(sea, np.nan, dem_w), "land": ~sea, "water_level_m": lev})
        f["sea_score"] = cut(s)
        f["event_level_m"] = np.full((H, W), lev)
    return f


def path(ty, bid):
    return os.path.join(P.FEAT_DIR, ty, bid.replace("#", "__") + ".npz")


def build(ty, b, rec):
    p = path(ty, b["box"])
    if os.path.exists(p):
        return p
    fl, dry, obs = label_masks(b)
    arr = {"flooded": fl, "dry": dry, "observed_land": obs}
    arr.update({k: np.asarray(v, np.float32) for k, v in compute(ty, b, rec).items()})
    os.makedirs(os.path.dirname(p), exist_ok=True)
    np.savez_compressed(p + ".tmp.npz", **arr)
    os.replace(p + ".tmp.npz", p)
    return p


def file_sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def run(ty, split, pooled_river=False):
    """Build the boxes of one split. pooled_river: the river training boxes, built with every type's features for
    the pooled models (flash pooling and the comparison model)."""
    from validation import guard
    man = json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json")))
    if split == "test":
        from validation.v30mb import evaluate as E
        E.check_tag()
    recs = {r["id"]: r for r in man["records"]}
    boxes = [b for b in man["boxes"] if b["split"] == split]
    log = os.path.join(P.CACHE, f"features_{ty}_{split}.json")
    done = json.load(open(log)) if os.path.exists(log) else {}
    for b in boxes:
        k = b["box"]
        if k in done and (done[k].get("ok") or done[k].get("tries", 0) >= 2):
            continue                 # built, or failed twice (one unchanged retry) -> unavailable
        guard.wait(k)
        t0 = dt.datetime.now()
        try:
            p = build(ty, b, recs[b["event"]])
            done[k] = {"ok": True, "sha256": file_sha(p), "s": (dt.datetime.now() - t0).seconds}
        except Exception as ex:      # noqa: BLE001
            done[k] = {"ok": False, "error": f"{type(ex).__name__}: {str(ex)[:200]}",
                       "tries": done.get(k, {}).get("tries", 0) + 1}
        json.dump(done, open(log + ".tmp", "w"), indent=1, sort_keys=True)
        os.replace(log + ".tmp", log)
        print(k, done[k], flush=True)


if __name__ == "__main__":
    from validation import guard
    from validation.v21 import protocol as P21
    guard.single_job()
    P21.no_battery_pause()
    guard.ee_init()
    run(sys.argv[1], sys.argv[2])
