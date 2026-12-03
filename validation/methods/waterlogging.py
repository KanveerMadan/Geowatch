"""M3 waterlogging. Candidate: the frozen round-3 model anc_elev_lgbm_wl (lambda = 1.0), hash unchanged."""
import hashlib
import os
import pickle
import sys

import numpy as np

from validation.methods.common import baseline

FROZEN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frozen")
MODEL = os.path.join(FROZEN, "anc_elev_lgbm_wl__fluvial.pkl")
MODEL_SHA = "4e3f87381f725e4ac0b4d2a1067d81e72c97984693c478f87cd3a0a0b60e29a5"
LAMBDA = 1.0


def load(path=MODEL):
    raw = open(path, "rb").read()
    if hashlib.sha256(raw).hexdigest() != MODEL_SHA:
        raise RuntimeError("the frozen waterlogging model does not match its SHA-256")
    sys.path.insert(0, os.path.expanduser("~/.cache/geowatch/flood_learned/pylib"))
    m = pickle.loads(raw)
    if float(m["lambda"]) != LAMBDA:
        raise RuntimeError("the frozen model's lambda is not 1.0")
    return m


def pct_within(v):
    """Within-unit percentile of each finite value, missing = NaN (round 3's model_r3._pct_within, unchanged)."""
    from scipy.stats import rankdata
    v = np.asarray(v, np.float64)
    out = np.full(v.shape, np.nan)
    ok = np.isfinite(v)
    if ok.sum() > 1:
        out[ok] = (rankdata(v[ok]) - 1) / (ok.sum() - 1)
    return out


# NaN here is the model's own encoding, not missing data: no sea level inland, never water in the JRC record.
STRUCTURAL = ("sea_spill_m", "shield_depth_m", "sea_conn_1m", "sea_conn_2m", "sea_conn_3m", "jrc_recurrence")


def candidate(t, model):
    """t: {"X": cells x features, "F": names, "ev": {name: values}} of one unit, in round 3's form. A cell with any
    non-structural feature missing is not scored; a feature missing on every cell leaves no score at all."""
    cols = []
    for f in model["feats"]:
        v = t["X"][:, t["F"].index(f)] if f in t["F"] else t["ev"][f]
        cols.append(np.asarray(v, np.float64))
    D = np.stack(cols, axis=1)
    need = [k for k, f in enumerate(model["feats"]) if f not in STRUCTURAL]
    elev = np.asarray(t["X"][:, t["F"].index("elev_glo30")], np.float64)
    ok = np.isfinite(D[:, need]).all(axis=1) & np.isfinite(elev)
    a = pct_within(-elev)[:, None]
    b = model["base"].decision_function(np.nan_to_num(a, nan=0.5))
    f = model["lgbm"].predict(D, raw_score=True)
    return np.where(ok, np.float32(b + model["lambda"] * f), np.nan)


__all__ = ["LAMBDA", "MODEL", "MODEL_SHA", "STRUCTURAL", "baseline", "candidate", "load", "pct_within"]
