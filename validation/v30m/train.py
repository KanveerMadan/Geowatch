"""
§4 and §5 step 3: train the 30 m correction and choose lambda, on training clusters only (v2's design and settings,
validation/v2/train.py), with the plan's event score: the mean of the event's per-box AUCs.

    python -m validation.v30m.train <type>

Reads the training boxes of data/validation/manifests_30m/<type>.json and their features; never a test box. Writes
validation/v30m/models/<type>.npz (v2's NumPy tree export; SHA-256 recorded) and <type>.json.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

from validation.evaluate import auc
from validation.v2 import model as Mod
from validation.v2 import train as T2
from validation.v30m import features as F
from validation.v30m import protocol as P


def npz_path(ty):
    return os.path.join(P.MODELS, f"{ty}.npz")


def meta_path(ty):
    return os.path.join(P.MODELS, f"{ty}.json")


def box_table(ty, b, sha):
    """(X, y, elevation) of a box's usable cells: observed land with every feature; or None (fewer than 50/50)."""
    p = F.path(ty, b["box"])
    if F.file_sha(p) != sha:
        raise RuntimeError(f"{b['box']}: features differ from the build log")
    z = np.load(p)
    names = P.features(ty)
    X = np.stack([z[n].astype(np.float64) for n in names], -1)
    el = z["elevation_m"].astype(np.float64)
    use = (z["flooded"] | z["dry"]) & np.isfinite(X).all(-1) & np.isfinite(el)
    y = z["flooded"][use]
    if int(y.sum()) < P.MIN_FLOODED or int((~y).sum()) < P.MIN_DRY:
        return None
    return {"X": X[use], "y": y.astype(np.int8), "elev": el[use]}


def events(ty, split):
    man = json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json")))
    log = json.load(open(os.path.join(P.CACHE, f"features_{ty}_{split}.json")))
    by, skipped = {}, {}
    for b in man["boxes"]:
        if b["split"] != split:
            continue
        lg = log.get(b["box"], {})
        if not lg.get("ok"):
            skipped[b["box"]] = "features could not be read: " + lg.get("error", "not built")
            continue
        t = box_table(ty, b, lg["sha256"])
        if t is None:
            skipped[b["box"]] = "fewer than 50 flooded or 50 dry cells with every input"
            continue
        e = by.setdefault(b["cluster"], {"cluster": b["cluster"], "boxes": []})
        e["boxes"].append(t | {"box": b["box"], "features_sha256": lg["sha256"]})
    return [by[k] for k in sorted(by)], skipped


def fit(evs, feats):
    """v2's fit: each event (cluster) weighs the same."""
    flat = [{"X": np.concatenate([b["X"] for b in e["boxes"]]), "y": np.concatenate([b["y"] for b in e["boxes"]])}
            for e in evs]
    return T2.fit(flat, feats)


def event_aucs(e, booster):
    """Per lambda: the mean of the event's per-box AUCs."""
    out = {lam: [] for lam in P.LAMBDAS}
    for b in e["boxes"]:
        f = booster.predict(b["X"], raw_score=True)
        y = b["y"].astype(bool)
        for lam in P.LAMBDAS:
            s = Mod.combine(b["elev"], f, lam)
            out[lam].append(auc(s[y], s[~y]))
    return {lam: float(np.mean(v)) for lam, v in out.items()}


def run(ty):
    feats = P.features(ty)
    evs, skipped = events(ty, "train")
    print(f"{ty}: {len(evs)} training clusters, {sum(len(e['boxes']) for e in evs)} boxes; skipped {len(skipped)}",
          flush=True)
    cv = []
    for e in evs:
        rest = [x for x in evs if x is not e]
        b, _ = fit(rest, feats)
        a = event_aucs(e, b)
        cv.append({"cluster": e["cluster"], "boxes": len(e["boxes"]), "auc": {str(k): v for k, v in a.items()}})
        print(" fold", e["cluster"][:50], {k: round(v, 3) for k, v in a.items()}, flush=True)
    lam, means = T2.choose(cv)
    b, n_rows = fit(evs, feats)
    os.makedirs(P.MODELS, exist_ok=True)
    sha = Mod.export(b, feats, lam, npz_path(ty))
    m = {k: v for k, v in np.load(npz_path(ty)).items()}
    m["feats"] = feats
    X = np.concatenate([x["X"] for e in evs for x in e["boxes"]])
    diff = float(np.max(np.abs(Mod.raw(m, X) - b.predict(X, raw_score=True))))
    if diff > 1e-9:
        raise RuntimeError(f"the NumPy tree walk differs from LightGBM by {diff}")
    meta = {"type": ty, "plan_name": P.NAMES[ty], "features": feats,
            "monotone": {f: P.MONOTONE[f] for f in feats if f in P.MONOTONE}, "params": P.LGBM,
            "lambda": lam, "lambda_cv_mean_auc": {str(k): v for k, v in means.items()}, "cv": cv,
            "lambda_rule": "best mean per-event score (the mean of the event's per-box AUCs) in leave-one-cluster-out "
                           "cross-validation on the training clusters; ties go to the smaller lambda",
            "stop": (f"lambda = 0 was chosen: the method is plain elevation, so {P.NAMES[ty]} is scored as plain "
                     "elevation only") if lam == 0 else None,
            "training_clusters": [{"cluster": e["cluster"], "boxes": [{"box": x["box"], "cells": int(len(x["y"])),
                                                                        "flooded": int(x["y"].sum()),
                                                                        "features_sha256": x["features_sha256"]}
                                                                       for x in e["boxes"]]} for e in evs],
            "training_skipped": skipped, "n_rows": n_rows, "model_sha256": sha,
            "walk_vs_lightgbm_max_abs_diff": diff,
            "importance_gain": dict(zip(feats, (float(v) for v in b.feature_importance("gain")))),
            "importance_split": dict(zip(feats, (int(v) for v in b.feature_importance("split")))),
            "lightgbm_version": T2.lgb().__version__}
    json.dump(meta, open(meta_path(ty), "w"), indent=1, sort_keys=True)
    print(f"{ty}: lambda {lam}; CV mean by lambda {({k: round(v, 4) for k, v in means.items()})}; model {sha[:12]}")
    return meta


if __name__ == "__main__":
    from validation import guard
    guard.single_job()
    guard.wait("train")
    run(sys.argv[1])
