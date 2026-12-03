"""
Event chips: the inputs of one box, cached in ~/.cache/geowatch/validation/chips/<type>/<event>.npz.
A layer that could not be read is absent from the chip and the event is unavailable; it is never filled.
"""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np

from validation import inputs as I
from validation import protocol as P

MISSING = "required pre-event input not available"


def label(e):
    """(flooded, dry, grid, centre, sha) of an event; or (None, reason)."""
    p = os.path.join(P.LABELS, f"{e['id']}.npz")
    if not os.path.exists(p):
        return None, "label could not be read"
    z = np.load(p, allow_pickle=False)
    m = json.loads(str(z["meta"]))
    if m.get("why"):
        return None, m["why"]
    h = hashlib.sha256()
    for k in ("flooded", "clear_perc", "perm"):
        h.update(np.ascontiguousarray(z[k]).tobytes())
    f, c, w = z["flooded"], z["clear_perc"], z["perm"]
    if e["source"] == "GFD v1":
        observed = np.isfinite(c) & (c >= P.CLEAR_PERC_MIN)
    else:
        observed = c > 0
    fl = (f == 1) & (w != 1)
    dry = observed & (f == 0) & (w != 1)
    return {"flooded": fl, "dry": dry, "grid": m["grid"], "centre": m["centre"], "sha256": h.hexdigest(),
            "meta": m}, None


def _build(ty, e, lab):
    g = lab["grid"]
    out, why = {}, None
    t = I.terrain(g)
    out.update(elevation_m=t["elevation_m"], hand_m=t["hand_m"], upa_km2=t["upa_km2"], land=t["land"])
    if e["source"] != "GFD v1":
        out["jrc_pct"] = I.jrc(g)
    if ty == "pluvial":
        out["rain72_mm"] = I.rain72(g, e)
    elif ty == "flash_flood":
        out["rain3h_mm_h"] = I.rain3h_upstream(g, e)
    elif ty == "snowmelt":
        out["swe_loss_m"] = I.swe_loss_upstream(g, e)
    elif ty == "coastal" and t["land"].any() and not t["land"].all():
        lv = I.event_water_level(*lab["centre"], e)
        out["gtsm"] = lv
        out["water_level_m"] = None if lv is None else lv["level_m"]
    return out, why


def chip(ty, e, lab):
    """Inputs of one event, built once. Failures raise (the one retry is a second run); they are never cached."""
    d = os.path.join(P.CHIPS, ty)
    p = os.path.join(d, f"{e['id']}.npz")
    if not os.path.exists(p):
        os.makedirs(d, exist_ok=True)
        out, _ = _build(ty, e, lab)
        arr = {k: v for k, v in out.items() if isinstance(v, np.ndarray)}
        meta = {k: v for k, v in out.items() if not isinstance(v, np.ndarray)}
        np.savez_compressed(p + ".tmp.npz", meta=np.array(json.dumps(meta)), **arr)
        os.replace(p + ".tmp.npz", p)
    z = np.load(p, allow_pickle=False)
    out = {k: z[k] for k in z.files if k != "meta"}
    return out | json.loads(str(z["meta"]))


def chip_sha(c) -> str:
    h = hashlib.sha256()
    for k in sorted(c):
        h.update(k.encode())
        v = c[k]
        h.update(np.ascontiguousarray(v).tobytes() if isinstance(v, np.ndarray) else json.dumps(v, sort_keys=True).encode())
    return h.hexdigest()


def usable(ty, c, lab, method):
    """Cells that can be scored: every input of the candidate and of the baseline is there, on land, not permanent
    water. Reads inputs only; no score is computed. Returns (mask, reason)."""
    from validation.methods.common import log_area
    ok = np.asarray(c["land"], bool) & np.isfinite(c["elevation_m"])
    for k in method.INPUTS:
        if k in ("land", "elevation_m"):
            continue
        v = c.get(k)
        if v is None:
            if k == "water_level_m" and np.asarray(c["land"], bool).all():
                return None, "the box does not touch the coastline"
            return None, f"{MISSING}: {k}"
        if k == "upa_km2":
            v = log_area(v)
        if isinstance(v, np.ndarray):
            if not np.isfinite(v).any():
                return None, f"{MISSING}: {k}"
            ok &= np.isfinite(v)
    if "jrc_pct" in c:
        j = c["jrc_pct"]
        ok &= np.isfinite(j) & (np.nan_to_num(j, nan=100.0) < P.JRC_PERMANENT_PCT)
    return ok, None
