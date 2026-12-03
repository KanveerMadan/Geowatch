"""
The evaluator (§2, §5 step 3). Scores one type once and writes results/<type>.json.

    python -m validation.evaluate lock                 # before the lock tag: write validation/lock.json
    python -m validation.evaluate check
    python -m validation.evaluate score <type>
    python -m validation.evaluate unavailable          # M8 ice jam and M9 records

It refuses to run if a manifest, method, threshold or evaluator hash differs from the lock, if the lock tag is not
on the remote, or if the type already has a record.
"""
from __future__ import annotations

import datetime as dt
import glob
import hashlib
import importlib
import json
import os
import subprocess
import sys

import numpy as np

from validation import protocol as P

LOCK = os.path.join(P.ROOT, "validation", "lock.json")
TAG = "flood-final-lock"
GROUPS = {
    "plan": ["FLOOD_FINAL_PLAN.md"],
    "thresholds": ["validation/protocol.py"],
    "methods": ["validation/methods/*.py", "validation/frozen/*"],
    "manifests": ["data/validation/manifests/*.json", "data/validation/footprints/*.geojson",
                  "data/validation/footprints/settlements.json"],
    "evaluator": ["validation/evaluate.py", "validation/chips.py", "validation/inputs.py", "validation/grid.py",
                  "validation/m3.py", "validation/scenario.py", "validation/registry.py", "validation/manifests.py",
                  "validation/gfd.py", "validation/ems.py", "validation/footprints.py", "validation/guard.py"],
}


class Refused(RuntimeError):
    pass


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        while b := fh.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def hashes(root=None):
    root = root or P.ROOT
    out = {}
    for g, pats in GROUPS.items():
        fs = sorted({os.path.relpath(f, root) for p in pats for f in glob.glob(os.path.join(root, p)) if os.path.isfile(f)})
        out[g] = {f: sha(os.path.join(root, f)) for f in fs}
    return out


def check(root=None, lock=None):
    lock = lock or json.load(open(LOCK))
    now = hashes(root)
    for g in GROUPS:
        if now[g] != lock["sha256"].get(g):
            a, b = now[g], lock["sha256"].get(g) or {}
            bad = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
            raise Refused(f"{g} differ from the lock: {', '.join(bad)}")
    return True


def _git(*a):
    return subprocess.check_output(["git", "-C", P.ROOT, *a], text=True).strip()


def check_tag():
    t = _git("rev-list", "-n", "1", TAG)
    remote = _git("ls-remote", "origin", f"refs/tags/{TAG}^{{}}").split()
    if not remote or remote[0] != t:
        raise Refused("the lock tag is not pushed")
    if subprocess.run(["git", "-C", P.ROOT, "merge-base", "--is-ancestor", t, "HEAD"]).returncode:
        raise Refused("HEAD does not contain the lock")
    locked = json.loads(_git("show", f"{TAG}:validation/lock.json"))
    if locked != json.load(open(LOCK)):
        raise Refused("validation/lock.json differs from the tagged one")
    return t


# ── metrics ─────────────────────────────────────────────────────────────
def auc(pos, neg):
    """Rank AUC; a tied pair counts one half."""
    from scipy.stats import rankdata
    pos, neg = np.asarray(pos, np.float64), np.asarray(neg, np.float64)
    if not (np.isfinite(pos).all() and np.isfinite(neg).all() and len(pos) and len(neg)):
        raise ValueError("AUC needs finite scores of both classes")
    r = rankdata(np.r_[pos, neg])
    return float((r[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def event_auc(boxes):
    """Pooled boxes of one event. boxes: [(candidate, baseline, flooded, dry)]. Both scores are read on the same cells:
    those where both are finite. None when fewer than 50 flooded or 50 dry remain."""
    c, b, y = [], [], []
    for s, t, f, d in boxes:
        ok = np.isfinite(s) & np.isfinite(t) & (f | d)
        c.append(s[ok])
        b.append(t[ok])
        y.append(f[ok])
    c, b, y = (np.concatenate(v) for v in (c, b, y))
    n1, n0 = int(y.sum()), int((~y).sum())
    if min(n1, n0) < P.MIN_FLOODED:
        return None
    return {"flooded": n1, "dry": n0, "candidate_auc": auc(c[y], c[~y]), "baseline_auc": auc(b[y], b[~y])}


def decide_classification(rows):
    """(outcome, reason, means) from the per-event rows (§1.3, §2)."""
    n = len(rows)
    if n < P.MIN_EVENTS:
        return "unavailable", f"{n} independent event{'s' if n != 1 else ''} with trustworthy evidence, 2 are needed", None
    mc, mb = (float(np.mean([r[k] for r in rows])) for k in ("candidate_auc", "baseline_auc"))
    means = {"candidate": mc, "baseline": mb}
    best, name = (mc, "validated") if mc > mb else (mb, "validated_baseline")
    if best >= P.MEAN_AUC_MIN:
        return name, (f"mean AUC {best:.3f} over {n} events reaches 0.70" if name == "validated" else
                      f"the elevation baseline's mean AUC {best:.3f} over {n} events reaches 0.70 and the candidate "
                      f"({mc:.3f}) does not beat it"), means
    return "unavailable", f"mean AUC below 0.70 over {n} events: candidate {mc:.3f}, baseline {mb:.3f}", means


def decide_scenario(rows):
    n = len(rows)
    if n < P.MIN_EVENTS:
        return "unavailable", f"{n} independent event{'s' if n != 1 else ''} with a usable footprint, 2 are needed", None
    m = float(np.mean([r["iou"] for r in rows]))
    low = [r["event"] for r in rows if r["capture"] < P.CAPTURE_MIN]
    if m >= P.MEAN_IOU_MIN and not low:
        return "validated", f"mean IoU {m:.3f} over {n} events and at least 70% of samples captured in each", {"iou": m}
    why = []
    if m < P.MEAN_IOU_MIN:
        why.append(f"mean IoU {m:.3f} is below 0.30")
    if low:
        why.append(f"fewer than 70% of corridor samples captured in {', '.join(low)}")
    return "unavailable", "; ".join(why), {"iou": m}


# ── scoring ─────────────────────────────────────────────────────────────
def _used(man):
    ev = {}
    for r in man["records"]:
        if r["status"] == "used":
            ev.setdefault(r["event"], []).append(r)
    return ev


def score_classification(ty, man):
    from validation import chips
    m = importlib.import_module(f"validation.methods.{ty}")
    rows, labels = [], {}
    for ev, recs in sorted(_used(man).items()):
        boxes = []
        for r in recs:
            lab, why = chips.label({"id": r["id"], "source": r["source"]})
            if lab is None or lab["sha256"] != r["label_sha256"]:
                raise Refused(f"{r['id']}: label differs from the manifest ({why})")
            c = chips.chip(ty, {"id": r["id"], "source": r["source"], "began": r["date"][0], "ended": r["date"][1]}, lab)
            if chips.chip_sha(c) != r["chip_sha256"]:
                raise Refused(f"{r['id']}: inputs differ from the manifest")
            ok, why = chips.usable(ty, c, lab, m)
            s, b = (np.where(ok, f(c), np.nan) for f in (m.candidate, m.baseline))
            boxes.append((s, b, lab["flooded"], lab["dry"]))
            labels[r["id"]] = lab["sha256"]
        a = event_auc(boxes)
        if a is None:
            raise Refused(f"{ev}: too few scored cells, the manifest says otherwise")
        rows.append({"event": ev, "date": recs[0]["date"], "boxes": [r["id"] for r in recs]} | a)
    return rows, labels


def score_waterlogging(man):
    from validation import m3
    from validation.methods import waterlogging as W
    model = W.load()
    rows, labels = [], {}
    for ev, recs in sorted(_used(man).items()):
        boxes = []
        for r in recs:
            t = m3.table(r["id"])
            if t["label_sha256"] != r["label_sha256"] or t["sha256"] != r["input_sha256"]:
                raise Refused(f"{r['id']}: label or inputs differ from the manifest")
            s = W.candidate(t, model)
            b = W.baseline({"elevation_m": t["X"][:, t["F"].index("elev_glo30")]})
            boxes.append((s, b, t["y"] == 1, t["y"] == 0))
            labels[r["id"]] = t["label_sha256"]
        a = event_auc(boxes)
        if a is None:
            raise Refused(f"{ev}: too few scored cells, the manifest says otherwise")
        rows.append({"event": ev, "date": recs[0]["date"], "boxes": [r["id"] for r in recs]} | a)
    return rows, labels


def corridor_of(ty, r):
    from validation import inputs as I
    from validation import scenario as S
    from validation.methods import common, debris_flow_glof, embankment_dam_breach
    g = r["grid"]
    p = os.path.join(P.CHIPS, ty, f"{r['id']}.npz")
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        e = I.ranged(I.pixels(I.fabdem().select(0).rename("e").toFloat(), g, "fabdem")["e"], "elevation_m")
        np.savez_compressed(p, elevation_m=e)
    e = np.load(p)["elevation_m"]
    path = common.steepest_path(e, S.outlet_cell(r["id"], g, e))
    if ty == "debris_flow_glof":
        v = r["inputs"].get("volume_m3") or sum(debris_flow_glof.area_volume(a) for a in r["inputs"]["lake_areas_m2"])
        s = debris_flow_glof.laharz_on_path(e, path, v)
        out = None if s is None else np.nan_to_num(s, nan=-1.0) > 0
    else:
        v = r["inputs"]["volume_m3"]
        out = embankment_dam_breach.corridor(e, path, v, r["inputs"]["height_m"])
    return e, path, out, v


def overlap(pred, ref, samples):
    iou = float((pred & ref).sum() / (pred | ref).sum())
    cap = float(np.mean([pred[s] for s in samples]))
    return iou, cap


def score_scenario(ty, man):
    from validation import scenario as S
    rows, labels = [], {}
    for ev, recs in sorted(_used(man).items()):
        r = recs[0]
        if S.geometry_sha(ev) != r["reference_sha256"]:
            raise Refused(f"{ev}: footprint differs from the manifest")
        g = r["grid"]
        ref = S.reference(ev, g)
        e, path, pred, v = corridor_of(ty, r)
        if pred is None:
            raise Refused(f"{ev}: a required input is missing")
        pts = S.samples(ref) + [S.to_cell(g, q["lon"], q["lat"]) for q in r["settlements"]]
        iou, cap = overlap(pred, ref, pts)
        rows.append({"event": ev, "date": r["date"], "iou": iou, "capture": cap, "samples": len(pts),
                     "reference_cells": int(ref.sum()), "corridor_cells": int(pred.sum()), "path_cells": len(path),
                     "volume_m3": v, "missing_elevation_cells": int((~np.isfinite(e)).sum())})
        labels[ev] = r["reference_sha256"]
    return rows, labels


def write(ty, rec):
    """The record, with the SHA-256 of its own content (every key but result_sha256)."""
    p = os.path.join(P.RESULTS, f"{ty}.json")
    if os.path.exists(p):
        raise Refused(f"{ty} already has a record; each type is scored once")
    rec["result_sha256"] = content_sha(rec)
    os.makedirs(P.RESULTS, exist_ok=True)
    json.dump(rec, open(p, "w"), indent=1, sort_keys=True)
    return p


def content_sha(rec):
    return hashlib.sha256(json.dumps({k: v for k, v in rec.items() if k != "result_sha256"},
                                     sort_keys=True).encode()).hexdigest()


def _base(ty):
    return {"type": ty, "lock_tag": TAG, "lock_commit": _git("rev-list", "-n", "1", TAG),
            "commit": _git("rev-parse", "HEAD"), "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}


def score(ty):
    if os.path.exists(os.path.join(P.RESULTS, f"{ty}.json")):
        raise Refused(f"{ty} already has a record; each type is scored once")
    check()
    check_tag()
    mp = os.path.join(P.MANIFESTS, f"{ty}.json")
    man = json.load(open(mp))
    if ty == "waterlogging":
        rows, labels = score_waterlogging(man)
    elif ty in P.SCENARIO:
        rows, labels = score_scenario(ty, man)
    else:
        rows, labels = score_classification(ty, man)
    outcome, reason, means = (decide_scenario if ty in P.SCENARIO else decide_classification)(rows)
    rec = _base(ty) | {"plan_name": man["plan_name"], "outcome": outcome, "reason": reason, "means": means,
                       "n_events": len(rows), "events": rows, "manifest_sha256": sha(mp), "label_sha256": labels,
                       "labels_sha256": hashlib.sha256(json.dumps(labels, sort_keys=True).encode()).hexdigest()}
    if man.get("statement"):
        rec["statement"] = man["statement"]
    write(ty, rec)
    print(json.dumps({k: rec[k] for k in ("type", "outcome", "reason", "means", "n_events")}, indent=1))
    return rec


UNSCORED = {"ice_jam": ("M8 ice jam", "no qualifying evidence source in this release"),
            "compound": ("M9", "no combination method in this release")}


def unavailable():
    check()
    check_tag()
    for ty, (name, why) in UNSCORED.items():
        write(ty, _base(ty) | {"plan_name": name, "outcome": "unavailable", "reason": why, "means": None, "n_events": 0,
                               "events": [], "manifest_sha256": None, "label_sha256": {}, "labels_sha256": None})


if __name__ == "__main__":
    a = sys.argv[1]
    if a == "lock":
        json.dump({"tag": TAG, "sha256": hashes()}, open(LOCK, "w"), indent=1, sort_keys=True)
    elif a == "check":
        print(check(), check_tag())
    elif a == "unavailable":
        unavailable()
    elif a == "score":
        from validation import guard
        guard.single_job()
        guard.wait(sys.argv[2])
        if sys.argv[2] != "waterlogging":
            guard.ee_init()
        score(sys.argv[2])
