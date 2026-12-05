"""The 30 m trained method: v2's frozen NumPy trees and combination (validation/v2/model.py), loaded from
validation/v30m/models/ and checked against the SHA-256 in their metadata."""
from __future__ import annotations

import json
import os

import numpy as np

from validation.v2.model import combine, raw, score_cells, sha  # noqa: F401
from validation.v30m import protocol as P


def npz_path(ty, root=None):
    return os.path.join(root, "validation", "v30m", "models", f"{ty}.npz") if root else os.path.join(P.MODELS, f"{ty}.npz")


def meta_path(ty, root=None):
    return npz_path(ty, root)[:-4] + ".json"


def load(ty, root=None):
    p, mp = npz_path(ty, root), meta_path(ty, root)
    meta = json.load(open(mp))
    if sha(p) != meta["model_sha256"]:
        raise RuntimeError(f"{ty}: the 30 m model does not match its SHA-256")
    zf = np.load(p, allow_pickle=False)
    m = {k: zf[k] for k in zf.files}
    m["feats"] = [str(f) for f in m["feats"]]
    m["lambda"] = float(m["lambda"])
    return m
