"""
The v2.1 method: v2's (validation/v2/model.py, unchanged): score = z(-elevation) + lambda * z(f(x)), with the frozen
trees read as NumPy arrays. Only the model paths are v2.1's (validation/v21/models/<type>.npz).
"""
from __future__ import annotations

import json
import os

import numpy as np

from validation.v2.model import combine, export, raw, score_cells, sha, trees_raw  # noqa: F401
from validation.v21 import protocol as P


def npz_path(ty):
    return os.path.join(P.MODELS, f"{ty}.npz")


def meta_path(ty):
    return os.path.join(P.MODELS, f"{ty}.json")


def load(ty, root=None):
    """The frozen v2.1 model of a type, checked against the SHA-256 in its metadata."""
    base = os.path.join(root, "validation", "v21", "models") if root else P.MODELS
    p, mp = os.path.join(base, f"{ty}.npz"), os.path.join(base, f"{ty}.json")
    meta = json.load(open(mp))
    if sha(p) != meta["model_sha256"]:
        raise RuntimeError(f"{ty}: the v2.1 model does not match its SHA-256")
    zf = np.load(p, allow_pickle=False)
    m = {k: zf[k] for k in zf.files}
    m["feats"] = [str(f) for f in m["feats"]]
    m["lambda"] = float(m["lambda"])
    return m
