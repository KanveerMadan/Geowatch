"""
§4 waterlogging at 30 m: the frozen round-3 model (frozen_r3, validation/methods/waterlogging.py, SHA-256 unchanged)
on a 2 km box, with round 3's own feature pipeline (experiments/flood_round3/build_r3._features: round 2's tables,
and wl_feats.ee_layers) and v1's strict canal layers (validation/m3.canals_strict), all unchanged.

CHOICE: the unit is the 2 km box itself (round 3's units were 8 km boxes): the round-2 pipeline reads its own 2 km
margins, and the model's anchor (the within-unit elevation percentile) is taken within the scored box, as v1 did.
The plain-elevation comparison is round 3's table elevation (elev_glo30), as v1's M3 record.

All caches go under ~/.cache/geowatch/validation_30m/r3pipe; no round-2 or round-3 cache is written.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

from validation.v30m import protocol as P

PIPE = os.path.join(P.CACHE, "r3pipe")
R3 = os.path.expanduser("~/gw-floodproto")
WL = ("wl_jrc_month_prior", "wl_s1_season_prior", "wl_sm_antecedent", "wl_canal_dist_m", "wl_canal_len_250")


def _pipe():
    os.environ["GEOWATCH_BASELINE_CACHE"] = os.path.join(PIPE, "baselines")
    os.environ["GEOWATCH_LEARNED_CACHE"] = os.path.join(PIPE, "learned_inputs")
    os.environ["GEOWATCH_LEARNED_TABLES"] = os.path.join(PIPE, "learned_tables")
    if R3 not in sys.path:
        sys.path.insert(0, R3)
    from experiments.flood_baselines import build as BUILD
    from experiments.flood_learned import features as FT
    from experiments.flood_learned import fetch as F
    from experiments.flood_round3 import build_r3 as B
    from experiments.flood_round3 import wl_feats as WF
    for m, want in ((BUILD, "baselines"), (F, "learned_inputs"), (FT, "learned_tables")):
        if not m.CACHE.startswith(PIPE):
            raise RuntimeError(f"{m.__name__} was imported before its cache was redirected")
    B.REFS = os.path.join(PIPE, "refs")
    B.TABLES = os.path.join(PIPE, "tables")
    WF.OUTD = os.path.join(PIPE, "ev_wl")
    for d in (B.REFS, B.TABLES, WF.OUTD):
        os.makedirs(d, exist_ok=True)
    return B, WF


def unit(bid):
    return "wl30_" + bid.replace("#", "__")


def plain_of(ev):
    """The plain of a plains-route event id s1v3_<plain>_<year>."""
    return ev[len("s1v3_"):].rsplit("_", 1)[0]


def build(b, rec, flooded, dry):
    """Round 3's table and waterlogging features for one box: {"X", "F", wl features, "elevation_m"} (cells in
    row-major order of the box grid)."""
    from validation import m3
    from validation.v30m.features import box_grid
    B, WF = _pipe()
    n = unit(b["box"])
    g = box_grid(b)
    peak = rec["date"][0]
    meta = {"unit": n, "event": peak, "peak": peak, "type": "waterlogging", "grid": g, "block": 1}
    rp = os.path.join(B.REFS, f"{n}.npz")
    if not os.path.exists(rp):
        np.savez_compressed(rp, flooded=flooded, valid=flooded | dry, meta=np.array(json.dumps(meta)))
    tp = B._features(n, rp, meta)
    z = np.load(tp, allow_pickle=False)
    tm = json.loads(str(z["meta"]))
    if tuple(tm["shape"]) != tuple(g["shape"]):
        raise RuntimeError(f"{n}: table shape {tm['shape']} is not the box's {g['shape']}")
    feats = list(tm["features"])
    ee = __import__("ee")
    ev = WF.ee_layers(ee, g, peak, peak)
    dist, ln, _ = m3.canals_strict(g, plain_of(b["event"]))
    ev["wl_canal_dist_m"], ev["wl_canal_len_250"] = dist, ln
    out = {"X": np.asarray(z["X"], np.float32), "F": np.array(feats),
           "elevation_m": np.asarray(z["X"][:, feats.index("elev_glo30")], np.float32).reshape(g["shape"])}
    out.update({k: np.asarray(ev[k], np.float32).ravel() for k in WL})
    return out


def table(z):
    """Round 3's form of a stored box: {"X", "F", "ev"}."""
    return {"X": z["X"], "F": [str(f) for f in z["F"]], "ev": {k: z[k] for k in WL}}
