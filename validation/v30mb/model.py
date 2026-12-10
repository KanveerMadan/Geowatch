"""The part B trained methods: v2's frozen NumPy trees and combination, loaded from validation/v30mb/models/ and
checked against the SHA-256 in their metadata."""
from __future__ import annotations

import json
import os

from validation.v2.model import combine, raw, score_cells, sha  # noqa: F401
from validation.v30mb import protocol as P


def npz_path(name, root=None):
    base = os.path.join(root, "validation", "v30mb", "models") if root else P.MODELS
    return os.path.join(base, f"{name}.npz")


def meta_path(name, root=None):
    return npz_path(name, root)[:-4] + ".json"


def load(name, root=None):
    import numpy as np
    p, mp = npz_path(name, root), meta_path(name, root)
    meta = json.load(open(mp))
    if sha(p) != meta["model_sha256"]:
        raise RuntimeError(f"{name}: the part B model does not match its SHA-256")
    zf = np.load(p, allow_pickle=False)
    m = {k: zf[k] for k in zf.files}
    m["feats"] = [str(f) for f in m["feats"]]
    m["lambda"] = float(m["lambda"])
    return m
