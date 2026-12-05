"""
The 30 m evaluator (FLOOD_30M_PLAN.md §1, §2, §4, §5 steps 4-5). Scores one type once and writes
results_30m/<type>.json.

    python -m validation.v30m.evaluate lock          # before the tag: write validation/v30m/lock.json
    python -m validation.v30m.evaluate check
    python -m validation.v30m.evaluate score <type>  # a type with test clusters
    python -m validation.v30m.evaluate stopped <type> # a type that stopped before a test (record, no score)

It refuses to score if a locked file differs from the lock, if the tag `flood-30m-lock` is not on the remote, or if the
type already has a 30 m record.

Score per box: ROC AUC over its cells with every input (>= 50 flooded and >= 50 dry, else the box is unavailable).
Per event (cluster): the mean of its box AUCs. Per type: the mean over test events. Bar (§4): >= 0.70 over >= 2
test clusters; `validated` if the method's mean is strictly above elevation's; `validated_baseline` if elevation
reaches 0.70 and the method does not beat it; otherwise unavailable at 30 m.
"""
from __future__ import annotations

import datetime as dt
import glob
import importlib
import json
import os
import subprocess
import sys

import numpy as np

from validation.evaluate import auc, content_sha, sha
from validation.v30m import protocol as P

LOCK = os.path.join(P.ROOT, "validation", "v30m", "lock.json")
TAG = "flood-30m-lock"
GROUPS = {
    "plan": ["FLOOD_30M_PLAN.md"],
    "thresholds": ["validation/v30m/protocol.py", "validation/v3/protocol.py", "validation/v21/protocol.py",
                   "validation/v2/protocol.py", "validation/protocol.py"],
    "manifests": ["data/validation/manifests_30m/*.json"],
    "models": ["validation/v30m/models/*"],
    "features": ["validation/v30m/features.py", "validation/v30m/labels.py", "validation/v30m/split.py",
                 "validation/v30m/ems_client.py", "validation/v30m/events.py", "validation/v21/features.py",
                 "validation/v2/hydro.py", "validation/inputs.py", "validation/grid.py", "validation/registry.py",
                 "validation/methods/common.py", "validation/methods/pluvial.py",
                 "validation/methods/flash_flood.py", "validation/methods/coastal.py",
                 "validation/methods/waterlogging.py", "validation/v30m/wl.py",
                 "validation/v30m/plains.py", "validation/m3.py"],
    "evaluator": ["validation/v30m/evaluate.py", "validation/v30m/model.py", "validation/v2/model.py",
                  "validation/v30m/train.py", "validation/v2/train.py", "validation/v30m/product_check.py",
                  "validation/v30m/area.py", "validation/evaluate.py", "validation/guard.py",
                  "validation/frozen/*"],
}
NO_METHOD = ("snowmelt", "ice_jam", "compound", "embankment_dam_breach")   # no 30 m method without test clusters


class Refused(RuntimeError):
    pass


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
        raise Refused("the 30 m lock tag is not pushed")
    if subprocess.run(["git", "-C", P.ROOT, "merge-base", "--is-ancestor", t, "HEAD"]).returncode:
        raise Refused("HEAD does not contain the 30 m lock")
    if json.loads(_git("show", f"{TAG}:validation/v30m/lock.json")) != json.load(open(LOCK)):
        raise Refused("validation/v30m/lock.json differs from the tagged one")
    return t


# ── decision ────────────────────────────────────────────────────────────
def decide(rows, name):
    n = len(rows)
    if n < P.MIN_CLUSTERS:
        return "unavailable", (f"{n} test event{'s' if n != 1 else ''} with a scored box, {P.MIN_CLUSTERS} are "
                               f"needed; {name} is unavailable at 30 m"), None
    mm, mb = (float(np.mean([r[k] for r in rows])) for k in ("method_auc", "elevation_auc"))
    means = {"method": mm, "elevation": mb}
    if mm >= P.MEAN_AUC_MIN and mm > mb:
        return "validated", (f"the method's mean AUC {mm:.3f} over {n} test events reaches 0.70 and beats plain "
                             f"elevation ({mb:.3f})"), means
    if mb >= P.MEAN_AUC_MIN:
        return "validated_baseline", (f"plain elevation's mean AUC {mb:.3f} over {n} test events reaches 0.70 and the "
                                      f"method ({mm:.3f}) does not beat it"), means
    return "unavailable", (f"neither reaches 0.70 over {n} test events (method {mm:.3f}, plain elevation {mb:.3f}); "
                           f"{name} is unavailable at 30 m"), means


def bootstrap_gain(rows, n=P.BOOTSTRAP_N, seed=P.SEED):
    if len(rows) < 2:
        return None
    g = np.array([r["method_auc"] - r["elevation_auc"] for r in rows])
    rng = np.random.default_rng(seed)
    m = g[rng.integers(0, len(g), (n, len(g)))].mean(1)
    return {"mean_gain": float(g.mean()), "ci95": [float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))],
            "resamples": n, "seed": seed, "decides_nothing": True}


# ── methods on one box ─────────────────────────────────────────────────
def box_scores(ty, z, model):
    """(method score, elevation score, usable mask) on one box's cells."""
    fl, dry = z["flooded"].astype(bool), z["dry"].astype(bool)
    el = z["elevation_m"].astype(np.float64)
    base = fl | dry
    if model is not None:
        X = np.stack([z[k].astype(np.float64) for k in model["feats"]], -1)
        ok = base & np.isfinite(el) & np.isfinite(X).all(-1)
        s = np.full(el.shape, np.nan)
        if ok.any():
            from validation.v30m import model as Mod
            s[ok] = Mod.score_cells(model, X[ok], el[ok])
        return s, -el, ok
    if ty == "waterlogging":
        from validation.methods import waterlogging as W
        from validation.v30m import wl
        H, Wd = el.shape
        s = np.asarray(W.candidate(wl.table(z), W.load()), np.float64).reshape(H, Wd)
        ok = base & np.isfinite(el) & np.isfinite(s)
        return s, -el, ok
    meth = importlib.import_module(f"validation.methods.{ty}")
    inp = {k: (z[k] if z[k].ndim else float(z[k])) for k in z.files}
    if "land" in inp:
        inp["land"] = np.asarray(inp["land"], bool)
    s = np.asarray(meth.candidate(inp), np.float64)
    ok = base & np.isfinite(el) & np.isfinite(s)
    return s, -el, ok


def score_events(ty, man, model, log):
    from validation.v30m import features as F
    rows, unavailable, boxes_out, labels = [], {}, [], {}
    by = {}
    for b in man["boxes"]:
        if b["split"] == "test":
            by.setdefault(b["cluster"], []).append(b)
    for k in sorted(set(man["test_clusters"])):
        aucs = []
        for b in sorted(by.get(k, []), key=lambda b: b["box"]):
            st = log.get(b["box"], {})
            row = {"box": b["box"], "cluster": k, "lonlat_bounds": b["lonlat_bounds"]}
            if not st.get("ok"):
                boxes_out.append(row | {"unavailable": "inputs could not be read (" + st.get("error", "not built") + ")"})
                continue
            p = F.path(ty, b["box"])
            if F.file_sha(p) != st["sha256"]:
                raise Refused(f"{b['box']}: features differ from the build log")
            z = np.load(p)
            s, e, ok = box_scores(ty, z, model)
            y = z["flooded"].astype(bool)[ok]
            n1, n0 = int(y.sum()), int((~y).sum())
            if min(n1, n0) < P.MIN_FLOODED:
                boxes_out.append(row | {"unavailable": f"{n1} flooded and {n0} dry cells with every input, 50 of each "
                                                       "are needed"})
                continue
            ev = z["elevation_m"].astype(np.float64)[ok]
            r = row | {"flooded": n1, "dry": n0, "method_auc": auc(s[ok][y], s[ok][~y]),
                       "elevation_auc": auc(e[ok][y], e[ok][~y]), "relief_m": float(ev.max() - ev.min()),
                       "hilly": bool(ev.max() - ev.min() >= P.HILLY_RELIEF_M), "features_sha256": st["sha256"]}
            boxes_out.append(r)
            aucs.append(r)
            labels[b["box"]] = b["label_sha256"]
        if not aucs:
            unavailable[k] = "unavailable: no box of the event could be scored" + (
                "" if by.get(k) else " (no box was drawn: none counts away from the training boxes)")
            continue
        rows.append({"event": k, "boxes": len(aucs), "method_auc": float(np.mean([a["method_auc"] for a in aucs])),
                     "elevation_auc": float(np.mean([a["elevation_auc"] for a in aucs])),
                     "dates": sorted({d for r in man["records"] if r["cluster"] == k for d in r["date"]})})
    return rows, unavailable, boxes_out, labels


def report(boxes):
    """Report only: per-box AUC spread, flat vs hilly boxes."""
    ok = [b for b in boxes if "method_auc" in b]
    if not ok:
        return None

    def spread(k, bs):
        v = np.array([b[k] for b in bs])
        return {"n": len(v), "min": float(v.min()), "p25": float(np.percentile(v, 25)), "median": float(np.median(v)),
                "p75": float(np.percentile(v, 75)), "max": float(v.max()), "mean": float(v.mean())} if len(v) else None
    return {"per_box_spread": {k: spread(k, ok) for k in ("method_auc", "elevation_auc")},
            "flat_vs_hilly": {h: {k: spread(k, [b for b in ok if b["hilly"] == (h == "hilly")])
                                  for k in ("method_auc", "elevation_auc")} for h in ("flat", "hilly")},
            "hilly_rule": f"box FABDEM relief >= {P.HILLY_RELIEF_M:.0f} m", "decides_nothing": True}


def _base(ty):
    return {"type": ty, "plan_name": P.NAMES[ty], "protocol": "FLOOD_30M_PLAN.md", "lock_tag": TAG,
            "lock_commit": _git("rev-list", "-n", "1", TAG), "commit": _git("rev-parse", "HEAD"),
            "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "scale": "30 m cells, 2 km boxes"}


def write(ty, rec):
    p = os.path.join(P.RESULTS, f"{ty}.json")
    if os.path.exists(p):
        raise Refused(f"{ty} already has a 30 m record; each type is scored once")
    rec["result_sha256"] = content_sha(rec)
    os.makedirs(P.RESULTS, exist_ok=True)
    json.dump(rec, open(p, "w"), indent=1, sort_keys=True)
    return p


def stop_reason(ty):
    mp = os.path.join(P.MANIFESTS, f"{ty}.json")
    if not os.path.exists(mp):
        return "no manifest"
    man = json.load(open(mp))
    if man.get("stop"):
        return man["stop"]
    from validation.v30m.features import is_trained
    if is_trained(ty, man):
        from validation.v30m import model as Mod
        meta = json.load(open(Mod.meta_path(ty)))
        pc = meta.get("product_check") or {}
        if not pc.get("ok"):
            return "fails product check: " + pc.get("reason", "not run")
    elif ty in NO_METHOD:
        return f"{len(man['test_clusters'])} test clusters but no fixed 30 m method in this release"
    return None


def method_text(ty, trained, lam=None):
    if trained:
        return (f"z(-elevation) + {lam} x z(f), f a LightGBM correction trained at 30 m on other floods (HAND, "
                "distance to river, upstream area, slope, relief, past water, clay, GHSL built-up"
                + {"pluvial": ", sink depth, flow accumulation", "flash_flood": ", stream power"}.get(ty, "") + ")")
    return {"pluvial": "v1 rain method: z(sink depth) + z(log upstream area) + z(IMERG 72 h event rain)",
            "flash_flood": "v1 flash method: z(log upstream area) - z(HAND) + z(IMERG max 3 h upstream intensity)",
            "coastal": "v1 sea-connection method: connected ground below the event sea level",
            "waterlogging": "the frozen round-3 model (frozen_r3)"}.get(ty, "")


def score(ty):
    if os.path.exists(os.path.join(P.RESULTS, f"{ty}.json")):
        raise Refused(f"{ty} already has a 30 m record; each type is scored once")
    check()
    check_tag()
    if stop_reason(ty):
        raise Refused(f"{ty} stopped before the test: {stop_reason(ty)}")
    mp = os.path.join(P.MANIFESTS, f"{ty}.json")
    man = json.load(open(mp))
    from validation.v30m.features import is_trained
    trained = is_trained(ty, man)
    model, meta = None, {}
    if trained:
        from validation.v30m import model as Mod
        model = Mod.load(ty)
        meta = json.load(open(Mod.meta_path(ty)))
    log = json.load(open(os.path.join(P.CACHE, f"features_{ty}_test.json")))
    rows, unavailable, boxes, labels = score_events(ty, man, model, log)
    outcome, reason, means = decide(rows, P.NAMES[ty])
    rec = _base(ty) | {"outcome": outcome, "reason": reason, "means": means, "n_events": len(rows), "events": rows,
                       "unavailable_events": unavailable, "boxes": boxes, "gain_bootstrap": bootstrap_gain(rows),
                       "report_only": report(boxes), "manifest_sha256": sha(mp), "label_sha256": labels,
                       "trained": trained, "lambda": meta.get("lambda"), "model_sha256": meta.get("model_sha256"),
                       "method": method_text(ty, trained, meta.get("lambda")), "scored": True}
    write(ty, rec)
    print(json.dumps({k: rec[k] for k in ("type", "outcome", "reason", "means", "n_events")}, indent=1))
    return rec


def stopped(ty):
    why = stop_reason(ty)
    if not why:
        raise Refused(f"{ty} did not stop; it is scored")
    check()
    check_tag()
    mp = os.path.join(P.MANIFESTS, f"{ty}.json")
    outcome = "fails product check" if why.startswith("fails product check") else "unavailable"
    rec = _base(ty) | {"outcome": outcome, "reason": why, "means": None, "n_events": 0, "events": [],
                       "manifest_sha256": sha(mp) if os.path.exists(mp) else None, "scored": False}
    write(ty, rec)
    print(ty, outcome + ":", why)


if __name__ == "__main__":
    a = sys.argv[1]
    if a == "lock":
        json.dump({"tag": TAG, "sha256": hashes()}, open(LOCK, "w"), indent=1, sort_keys=True)
    elif a == "check":
        print(check(), check_tag())
    elif a == "stopped":
        stopped(sys.argv[2])
    elif a == "score":
        from validation import guard
        guard.single_job()
        guard.wait(sys.argv[2])
        score(sys.argv[2])
