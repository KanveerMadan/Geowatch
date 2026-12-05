"""
§4 features, natively at 30 m, for one 2 km box; and the box's label masks and fixed-method inputs.
Cached in ~/.cache/geowatch/validation_30m/features/<type>/<box>.npz. A feature that could not be read is NaN and the
cell is unavailable; nothing is filled.

The trained-correction features are v2's (validation/v2/features.py via validation/v21/features.py, whose feature 7 is
GHSL built-up), computed on the box's own 30 m grid:
- HAND on FABDEM with v2's hydro.hand on the box plus a 3 km margin. CHOICE: at 30 m a cell is one FABDEM cell, so
  "HAND min" and "HAND mean" are the same value (both kept, so the feature list is v2's).
- CHOICE: "local relief (max - min within the cell)" is 0 for a single 30 m cell; at 30 m it is max - min of FABDEM
  over the 3 x 3 cells centred on the cell (90 m).
- log upstream area: MERIT Hydro upa on the 30 m grid. Distance to a MERIT channel, past water (JRC monthly history
  up to the year before), clay, GHSL built-up: v2.1's ee_cell, which samples directly at 30 m.
- rain extras: sink depth = priority-flood filled FABDEM - FABDEM, and log10 flow accumulation (km2), both from
  v2's hydro on the window. Flash: log upstream area x slope.

    python -m validation.v30m.features <type> train|test
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys

import numpy as np

from validation.v2 import hydro
from validation.v21 import features as F21
from validation.v30m import protocol as P


def box_grid(b):
    return {"crs": b["crs"], "transform": list(b["transform"]), "shape": list(b["shape"])}


def relief3(dem):
    from scipy import ndimage as nd
    a = np.where(np.isfinite(dem), dem, np.nan)
    mx = nd.generic_filter(a, np.max, size=3, mode="nearest")
    mn = nd.generic_filter(a, np.min, size=3, mode="nearest")
    return mx - mn


def label_masks(b):
    """(flooded, dry, observed-land) of a manifest box: the stored label, plus JRC permanent water and MERIT land
    (§2, the same rule as the QA), checked against the label's SHA-256."""
    from validation.v30m import labels as L
    from validation.v30m import split as S
    ev = b["box"].split("#")[0]
    _, boxes = L.load(ev)
    m, f, o, pl = next(x for x in boxes if x[0]["box"] == b["box"])
    if m["label_sha256"] != b["label_sha256"]:
        raise RuntimeError(f"{b['box']}: label differs from the manifest")
    jrc, land = S.box_inputs(m)
    perm = pl | (np.nan_to_num(jrc, nan=100.0) >= P.JRC_PERMANENT_PCT)
    obsland = o & land & ~perm
    return f & obsland, obsland & ~f, obsland


def compute(ty, b, year):
    g = box_grid(b)
    H, W = g["shape"]
    win, k, mg = F21.fine_grid(g)
    assert k == 1
    cell = win["transform"][0]
    dem_w, upa_w = F21.ee_fine(win)
    hand_w, acc_w = hydro.hand(dem_w, upa_w, cell, P.CHANNEL_KM2)
    cut = lambda a: np.asarray(a, np.float64)[mg:mg + H, mg:mg + W]      # noqa: E731
    dem = cut(dem_w)
    from validation.methods.common import log_area
    sl = F21.slope_deg(dem_w, cell)
    f = {"elevation_m": dem, "hand_min": cut(hand_w), "hand_mean": cut(hand_w), "slope_mean": cut(sl),
         "relief_m": cut(relief3(dem_w)), "log_upa": log_area(cut(upa_w))}
    f.update(F21.ee_cell(g, int(year)))
    if ty == "flash_flood":
        f["stream_power"] = f["log_upa"] * f["slope_mean"]
    if ty == "pluvial":
        fill, _, _ = hydro.flood(dem_w)
        f["sink_depth_m"] = cut(fill - dem_w)
        f["log_flowacc"] = log_area(cut(acc_w))
    for name in ("snowmelt", "ice_jam"):
        if ty == name:
            raise RuntimeError(f"{ty}: no 30 m feature code (no qualifying events at the split)")
    return f


def fixed_inputs(ty, b, rec):
    """v1's inputs for the fixed method of a 2-5 cluster type, on the box grid (validation/chips.py's layers)."""
    from validation import inputs as I
    g = box_grid(b)
    e = {"id": b["box"], "source": rec["source"], "began": rec["date"][0], "ended": rec["date"][1]}
    t = I.terrain(g)
    out = {"elevation_m": t["elevation_m"], "hand_m": t["hand_m"], "upa_km2": t["upa_km2"], "land": t["land"]}
    if ty == "pluvial":
        r = I.rain72(g, e)
        out["rain72_mm"] = np.full(t["land"].shape, np.nan) if r is None else r
    elif ty == "flash_flood":
        r = I.rain3h_upstream(g, e)
        out["rain3h_mm_h"] = np.full(t["land"].shape, np.nan) if r is None else r
    elif ty == "coastal":
        lv = I.event_water_level(*G_centre(g), e) if t["land"].any() and not t["land"].all() else None
        out["water_level_m"] = np.float64(np.nan if lv is None else lv["level_m"])
    return out


def G_centre(g):
    from validation import grid as G
    lon, lat = G.cell_lonlat(g)
    H, W = g["shape"]
    return float(lon[H // 2, W // 2]), float(lat[H // 2, W // 2])


def path(ty, bid):
    return os.path.join(P.FEAT_DIR, ty, bid.replace("#", "__") + ".npz")


def build(ty, b, rec, trained):
    p = path(ty, b["box"])
    if os.path.exists(p):
        return p
    fl, dry, obs = label_masks(b)
    year = int(rec["date"][0][:4])
    arr = {"flooded": fl, "dry": dry, "observed_land": obs}
    if ty == "waterlogging":
        from validation.v30m import wl
        arr.update(wl.build(b, rec, fl, dry))
    elif trained:
        arr.update({k: np.asarray(v, np.float32) for k, v in compute(ty, b, year).items()})
    else:
        arr.update({k: np.asarray(v, np.float32) if np.ndim(v) else np.float32(v)
                    for k, v in fixed_inputs(ty, b, rec).items()})
    os.makedirs(os.path.dirname(p), exist_ok=True)
    np.savez_compressed(p + ".tmp.npz", **arr)
    os.replace(p + ".tmp.npz", p)
    return p


def is_trained(ty, man):
    """§4: the trained correction is used for a trained type with >= 6 clusters (training clusters exist)."""
    return ty in P.TRAINED and bool(man["train_clusters"])


def file_sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def run(ty, split):
    from validation import guard
    man = json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json")))
    if man.get("stop"):
        print(ty, "stops:", man["stop"])
        return
    if split == "test":
        from validation.v30m import evaluate as E
        E.check_tag()
    trained = is_trained(ty, man)
    if split == "train" and not trained:
        print(ty, "has no training: nothing to build for training")
        return
    recs = {r["id"]: r for r in man["records"]}
    boxes = [b for b in man["boxes"] if b["split"] == split]
    log = os.path.join(P.CACHE, f"features_{ty}_{split}.json")
    done = json.load(open(log)) if os.path.exists(log) else {}
    for b in boxes:
        k = b["box"]
        if k in done and (done[k].get("ok") or done[k].get("tries", 0) >= 2):
            continue                 # built, or failed twice (rule 2: one unchanged retry) -> unavailable
        guard.wait(k)
        t0 = dt.datetime.now()
        try:
            p = build(ty, b, recs[b["event"]], trained)
            done[k] = {"ok": True, "sha256": file_sha(p), "s": (dt.datetime.now() - t0).seconds}
        except Exception as ex:      # noqa: BLE001
            done[k] = {"ok": False, "error": f"{type(ex).__name__}: {str(ex)[:200]}",
                       "tries": done.get(k, {}).get("tries", 0) + 1}
        json.dump(done, open(log + ".tmp", "w"), indent=1, sort_keys=True)
        os.replace(log + ".tmp", log)
        print(k, done[k], flush=True)


if __name__ == "__main__":
    from validation import guard
    guard.single_job()
    os.makedirs(P.CACHE, exist_ok=True)
    guard.ee_init()
    run(sys.argv[1], sys.argv[2])
