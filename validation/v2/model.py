"""
The v2 method (§3): score = z(-elevation) + lambda * z(f(x)), both z-scored over the box's scored cells, with f the
LightGBM correction's raw score.

The frozen model is NumPy arrays (validation/v2/models/<type>.npz), read here without LightGBM, so the evaluator and
the hosted app run the same trees. Training (validation/v2/train.py) checks the walk against LightGBM's own predict.
"""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np

from validation.methods.common import z
from validation.v2 import protocol as P


def npz_path(ty):
    return os.path.join(P.MODELS, f"{ty}.npz")


def meta_path(ty):
    return os.path.join(P.MODELS, f"{ty}.json")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def export(booster, feats, lam, path):
    """LightGBM booster -> arrays (numerical splits only)."""
    txt = booster.model_to_string()
    A = {k: [] for k in ("feat", "thr", "dec", "left", "right", "leaf")}
    ns, ls = [0], [0]
    for blk in txt.split("\nTree=")[1:]:
        kv = dict(x.split("=", 1) for x in blk.split("\n\n")[0].splitlines()[1:] if "=" in x)
        if int(kv.get("num_cat", 0)) != 0 or int(kv.get("is_linear", 0)):
            raise RuntimeError("categorical or linear trees are not supported")
        if int(kv["num_leaves"]) > 1:
            for k, src, ty in (("feat", "split_feature", int), ("thr", "threshold", float), ("dec", "decision_type", int),
                               ("left", "left_child", int), ("right", "right_child", int)):
                A[k] += [ty(v) for v in kv[src].split()]
        A["leaf"] += [float(v) for v in kv["leaf_value"].split()]
        ns.append(len(A["feat"]))
        ls.append(len(A["leaf"]))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:          # np.savez (not compressed) for byte-stable output
        np.savez(fh, feats=np.array(list(feats)), **{"lambda": np.float64(lam)},
                 feat=np.array(A["feat"], np.int32), thr=np.array(A["thr"], np.float64),
                 dec=np.array(A["dec"], np.int8), left=np.array(A["left"], np.int32),
                 right=np.array(A["right"], np.int32), leaf=np.array(A["leaf"], np.float64),
                 node_start=np.array(ns, np.int64), leaf_start=np.array(ls, np.int64))
    return sha(path)


def load(ty, root=None):
    """The frozen model of a type, checked against the SHA-256 in its metadata."""
    base = os.path.join(root, "validation", "v2", "models") if root else P.MODELS
    p, mp = os.path.join(base, f"{ty}.npz"), os.path.join(base, f"{ty}.json")
    meta = json.load(open(mp))
    if sha(p) != meta["model_sha256"]:
        raise RuntimeError(f"{ty}: the v2 model does not match its SHA-256")
    zf = np.load(p, allow_pickle=False)
    m = {k: zf[k] for k in zf.files}
    m["feats"] = [str(f) for f in m["feats"]]
    m["lambda"] = float(m["lambda"])
    return m


def trees_raw(m, D):
    """LightGBM's raw score (sum of leaf values) for rows D, its missing-value rules included."""
    D = np.asarray(D, np.float64)
    n = len(D)
    out = np.zeros(n)
    for a, b, la in zip(m["node_start"][:-1], m["node_start"][1:], m["leaf_start"][:-1]):
        if a == b:
            out += m["leaf"][la]
            continue
        node = np.zeros(n, np.int64)
        live = np.arange(n)
        while len(live):
            k = a + node[live]
            x = D[live, m["feat"][k]]
            dec = m["dec"][k].astype(np.int64)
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


def raw(m, X, chunk=8192):
    out = np.empty(len(X))
    for i in range(0, len(X), chunk):
        out[i:i + chunk] = trees_raw(m, X[i:i + chunk])
    return out


def combine(elevation, f, lam):
    """z(-elevation) + lambda * z(f) over the given cells (all finite)."""
    return z(-np.asarray(elevation, np.float64)) + lam * z(np.asarray(f, np.float64))


def score_cells(m, X, elevation):
    """The method's score of a box's scored cells (rows of X, all finite)."""
    return combine(elevation, raw(m, X), m["lambda"])
