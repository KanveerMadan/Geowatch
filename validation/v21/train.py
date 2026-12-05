"""
FLOOD_V21_PLAN.md (v2 §4 step 3, unchanged): train the correction and choose lambda, on training clusters only.

    python -m validation.v21.train <type>

Reads the training records of data/validation/manifests_v21/<type>.json and their features; never a test record.
Writes validation/v21/models/<type>.npz (the trees, SHA-256 recorded) and <type>.json (lambda, the cross-validation
table, feature importance, the training events).
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

from validation.evaluate import auc
from validation.v21 import features as F
from validation.v21 import model as Mod
from validation.v21 import protocol as P

LIGHTGBM = os.path.expanduser("~/.cache/geowatch/flood_learned/pylib")


def lgb():
    if LIGHTGBM not in sys.path:
        sys.path.append(LIGHTGBM)
    import lightgbm
    return lightgbm


def training_events(ty):
    man = json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json")))
    if man.get("stop"):
        raise SystemExit(f"{ty}: {man['stop']}")
    log = json.load(open(os.path.join(P.CACHE, f"features_{ty}_train.json")))
    ev, skipped = [], {}
    for r in man["records"]:
        if r["status"] != "train":
            continue
        if not log.get(r["id"], {}).get("ok"):
            skipped[r["id"]] = "features could not be read: " + log.get(r["id"], {}).get("error", "not built")
            continue
        if F.file_sha(F.path(ty, r["id"])) != log[r["id"]]["sha256"]:
            raise RuntimeError(f"{r['id']}: features differ from the build log")
        t = F.table(ty, r)
        u = t["use"]
        y = t["flooded"][u]
        if min(int(y.sum()), int((~y).sum())) < P.MIN_FLOODED:
            skipped[r["id"]] = "fewer than 50 flooded or 50 dry cells with every feature"
            continue
        ev.append({"id": r["id"], "cluster": r["cluster"], "X": t["X"][u], "y": y.astype(np.int8),
                   "elev": t["elevation_m"][u], "features_sha256": log[r["id"]]["sha256"]})
    return ev, skipped


def fit(events, feats):
    L = lgb()
    X = np.concatenate([e["X"] for e in events])
    y = np.concatenate([e["y"] for e in events])
    n = np.array([len(e["y"]) for e in events], np.float64)
    # each event weighs the same; weights average 1
    w = np.concatenate([np.full(len(e["y"]), len(X) / (len(events) * len(e["y"]))) for e in events])
    params = dict(P.LGBM, monotone_constraints=[P.MONOTONE.get(f, 0) for f in feats])
    ds = L.Dataset(X, label=y, weight=w, feature_name=list(feats), params={"feature_pre_filter": False})
    return L.train(params, ds), int(n.sum())


def event_aucs(e, f):
    """AUC of each lambda on one event, given the correction's raw scores f of its cells."""
    y = e["y"].astype(bool)
    return {lam: auc(*(lambda s: (s[y], s[~y]))(Mod.combine(e["elev"], f, lam))) for lam in P.LAMBDAS}


def choose(cv):
    """Best mean per-event AUC; ties go to the smaller lambda."""
    means = {lam: float(np.mean([r["auc"][str(lam)] for r in cv])) for lam in P.LAMBDAS}
    best = P.LAMBDAS[0]
    for lam in P.LAMBDAS[1:]:
        if means[lam] > means[best]:
            best = lam
    return best, means


def run(ty):
    feats = P.features(ty)
    events, skipped = training_events(ty)
    clusters = sorted({e["cluster"] for e in events})
    print(f"{ty}: {len(events)} training events in {len(clusters)} clusters; skipped {len(skipped)}", flush=True)
    cv = []
    for k in clusters:
        held = [e for e in events if e["cluster"] == k]
        rest = [e for e in events if e["cluster"] != k]
        b, _ = fit(rest, feats)
        for e in held:
            a = event_aucs(e, b.predict(e["X"], raw_score=True))
            cv.append({"event": e["id"], "cluster": k, "auc": {str(lam): v for lam, v in a.items()}})
        print(" fold", k[:40], {lam: round(v, 3) for lam, v in a.items()}, flush=True)
    lam, means = choose(cv)
    b, n_rows = fit(events, feats)
    sha = Mod.export(b, feats, lam, Mod.npz_path(ty))
    m = {k: v for k, v in np.load(Mod.npz_path(ty)).items()}
    m["feats"] = feats
    X = np.concatenate([e["X"] for e in events])
    diff = float(np.max(np.abs(Mod.raw(m, X) - b.predict(X, raw_score=True))))
    if diff > 1e-9:
        raise RuntimeError(f"the NumPy tree walk differs from LightGBM by {diff}")
    gain = dict(zip(feats, (float(v) for v in b.feature_importance("gain"))))
    split = dict(zip(feats, (int(v) for v in b.feature_importance("split"))))
    meta = {"type": ty, "plan_name": P.NAMES[ty], "features": feats,
            "monotone": {f: P.MONOTONE[f] for f in feats if f in P.MONOTONE}, "params": P.LGBM,
            "lambda": lam, "lambda_cv_mean_auc": {str(k): v for k, v in means.items()}, "cv": cv,
            "lambda_rule": "best mean per-event AUC in leave-one-cluster-out cross-validation on the training clusters; "
                           "ties go to the smaller lambda",
            "stop": (f"lambda = 0 was chosen: the method is plain elevation, so {P.NAMES[ty]} stays validated_baseline "
                     "and is not scored") if lam == 0 else None,
            "training_events": [{"id": e["id"], "cluster": e["cluster"], "cells": int(len(e["y"])),
                                 "flooded": int(e["y"].sum()), "features_sha256": e["features_sha256"]} for e in events],
            "training_skipped": skipped, "n_rows": n_rows, "model_sha256": sha,
            "walk_vs_lightgbm_max_abs_diff": diff, "importance_gain": gain, "importance_split": split,
            "lightgbm_version": lgb().__version__}
    json.dump(meta, open(Mod.meta_path(ty), "w"), indent=1, sort_keys=True)
    print(f"{ty}: lambda {lam}; CV mean AUC by lambda {({k: round(v, 4) for k, v in means.items()})}; model {sha[:12]}")
    return meta


if __name__ == "__main__":
    from validation import guard
    P.no_battery_pause()
    guard.single_job()
    guard.wait("train")
    run(sys.argv[1])
