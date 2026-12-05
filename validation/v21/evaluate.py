"""
The v2.1 evaluator (FLOOD_V21_PLAN.md; v2's §1 and §4 steps 4-5 unchanged). Scores one type once and writes
results_v21/<type>.json.

    python -m validation.v21.evaluate lock          # before the tag: write validation/v21/lock.json
    python -m validation.v21.evaluate check
    python -m validation.v21.evaluate score <type>
    python -m validation.v21.evaluate stopped <type> # a type that stopped before a test (record, no score)

It refuses to score if a locked file differs from the lock, if the tag `flood-v21-lock` is not on the remote, or if the
type already has a v2.1 record.
"""
from __future__ import annotations

import datetime as dt
import glob
import hashlib
import json
import os
import subprocess
import sys

import numpy as np

from validation.evaluate import auc, content_sha, sha
from validation.v21 import protocol as P

LOCK = os.path.join(P.ROOT, "validation", "v21", "lock.json")
TAG = "flood-v21-lock"
GROUPS = {
    "plan": ["FLOOD_V21_PLAN.md", "FLOOD_V2_PLAN.md"],
    "thresholds": ["validation/v21/protocol.py", "validation/v2/protocol.py", "validation/protocol.py"],
    "manifests": ["data/validation/manifests_v21/*.json"],
    "models": ["validation/v21/models/*"],
    "features": ["validation/v21/features.py", "validation/v2/hydro.py", "validation/inputs.py", "validation/chips.py",
                 "validation/grid.py", "validation/methods/common.py", "validation/methods/fluvial.py",
                 "validation/methods/flash_flood.py", "validation/methods/snowmelt.py",
                 "validation/methods/pluvial.py"],
    "evaluator": ["validation/v21/evaluate.py", "validation/v21/model.py", "validation/v2/model.py",
                  "validation/v21/train.py", "validation/v21/split.py", "validation/v21/product_check.py",
                  "validation/v21/area.py", "validation/evaluate.py",
                  "validation/manifests.py", "validation/guard.py"],
}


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
        raise Refused("the v2.1 lock tag is not pushed")
    if subprocess.run(["git", "-C", P.ROOT, "merge-base", "--is-ancestor", t, "HEAD"]).returncode:
        raise Refused("HEAD does not contain the v2.1 lock")
    if json.loads(_git("show", f"{TAG}:validation/v21/lock.json")) != json.load(open(LOCK)):
        raise Refused("validation/v21/lock.json differs from the tagged one")
    return t


# ── decision ────────────────────────────────────────────────────────────
def decide(rows, name):
    """(outcome, reason, means). §1.3-1.4: validated only if the method's mean is >= 0.70 and strictly above
    elevation's, over >= 2 events; anything else stays validated_baseline."""
    n = len(rows)
    if n < P.MIN_EVENTS:
        return "validated_baseline", (f"{n} test event{'s' if n != 1 else ''} with every input and 50 flooded and 50 dry "
                                      f"cells, {P.MIN_EVENTS} are needed; {name} stays on plain elevation"), None
    mm, mb = (float(np.mean([r[k] for r in rows])) for k in ("method_auc", "elevation_auc"))
    means = {"method": mm, "elevation": mb}
    if mm >= P.MEAN_AUC_MIN and mm > mb:
        return "validated", (f"the v2.1 method's mean AUC {mm:.3f} over {n} unseen test events reaches 0.70 and beats plain "
                             f"elevation ({mb:.3f})"), means
    why = []
    if mm < P.MEAN_AUC_MIN:
        why.append(f"the v2.1 method's mean AUC {mm:.3f} is below 0.70")
    if mm <= mb:
        why.append(f"it does not beat plain elevation ({mm:.3f} vs {mb:.3f})")
    return "validated_baseline", "; ".join(why) + f" over {n} unseen test events; {name} stays on plain elevation", means


def bootstrap_gain(rows, n=P.BOOTSTRAP_N, seed=P.SEED):
    """Paired bootstrap 95% CI of the mean gain (method - elevation) over events. Reporting only."""
    if len(rows) < 2:
        return None
    g = np.array([r["method_auc"] - r["elevation_auc"] for r in rows])
    rng = np.random.default_rng(seed)
    m = g[rng.integers(0, len(g), (n, len(g)))].mean(1)
    return {"mean_gain": float(g.mean()), "ci95": [float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))],
            "resamples": n, "seed": seed, "decides_nothing": True}


# ── scoring ─────────────────────────────────────────────────────────────
def score_events(ty, man, model, log):
    from validation.v21 import features as F
    from validation.v21 import model as Mod
    rows, unavailable, labels = [], {}, {}
    for r in sorted((r for r in man["records"] if r["status"] == "test"), key=lambda r: r["id"]):
        st = log.get(r["id"], {})
        if not st.get("ok"):
            unavailable[r["id"]] = "unavailable: features could not be read (" + st.get("error", "not built") + ")"
            continue
        if F.file_sha(F.path(ty, r["id"])) != st["sha256"]:
            raise Refused(f"{r['id']}: features differ from the build log")
        t = F.table(ty, r)
        u = t["use"]
        y = t["flooded"][u]
        n1, n0 = int(y.sum()), int((~y).sum())
        if min(n1, n0) < P.MIN_FLOODED:
            unavailable[r["id"]] = f"unavailable: {n1} flooded and {n0} dry cells with every input, 50 of each are needed"
            continue
        s = Mod.score_cells(model, t["X"][u], t["elevation_m"][u])
        b = -t["elevation_m"][u]
        rows.append({"event": r["id"], "cluster": r["cluster"], "date": r["date"], "flooded": n1, "dry": n0,
                     "method_auc": auc(s[y], s[~y]), "elevation_auc": auc(b[y], b[~y]),
                     "features_sha256": st["sha256"]})
        labels[r["id"]] = r["label_sha256"]
    return rows, unavailable, labels


def _base(ty):
    return {"type": ty, "protocol": "FLOOD_V21_PLAN.md", "lock_tag": TAG, "lock_commit": _git("rev-list", "-n", "1", TAG),
            "commit": _git("rev-parse", "HEAD"),
            "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "v1_record": f"results/{ty}.json", "v2_record": f"results_v2/{ty}.json"}


def write(ty, rec):
    p = os.path.join(P.RESULTS, f"{ty}.json")
    if os.path.exists(p):
        raise Refused(f"{ty} already has a v2.1 record; each type is scored once")
    rec["result_sha256"] = content_sha(rec)
    os.makedirs(P.RESULTS, exist_ok=True)
    json.dump(rec, open(p, "w"), indent=1, sort_keys=True)
    return p


def stop_reason(ty):
    man = json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json")))
    if man.get("stop"):
        return man["stop"]
    meta = json.load(open(os.path.join(P.MODELS, f"{ty}.json")))
    if meta.get("stop"):
        return meta["stop"]
    pc = meta.get("product_check") or {}
    if not pc.get("ok"):
        return "the product check failed: " + pc.get("reason", "not run")
    return None


def score(ty):
    if os.path.exists(os.path.join(P.RESULTS, f"{ty}.json")):
        raise Refused(f"{ty} already has a v2.1 record; each type is scored once")
    check()
    check_tag()
    if stop_reason(ty):
        raise Refused(f"{ty} stopped before the test: {stop_reason(ty)}")
    from validation.v21 import model as Mod
    mp = os.path.join(P.MANIFESTS, f"{ty}.json")
    man = json.load(open(mp))
    model = Mod.load(ty)
    meta = json.load(open(Mod.meta_path(ty)))
    log = json.load(open(os.path.join(P.CACHE, f"features_{ty}_test.json")))
    rows, unavailable, labels = score_events(ty, man, model, log)
    outcome, reason, means = decide(rows, P.NAMES[ty])
    rec = _base(ty) | {"plan_name": P.NAMES[ty], "outcome": outcome, "reason": reason, "means": means,
                       "lambda": meta["lambda"], "model_sha256": meta["model_sha256"], "n_events": len(rows),
                       "events": rows, "unavailable_events": unavailable, "gain_bootstrap": bootstrap_gain(rows),
                       "manifest_sha256": sha(mp), "label_sha256": labels,
                       "method": "z(-elevation) + lambda * z(f), f a LightGBM correction on terrain, drainage, water "
                                 "history, soil, built-up (GHSL) and snow-melt features, trained on other floods"}
    write(ty, rec)
    print(json.dumps({k: rec[k] for k in ("type", "outcome", "reason", "means", "n_events", "lambda")}, indent=1))
    return rec


def stopped(ty):
    """The v2.1 record of a type that stopped before a test: no score, it stays validated_baseline."""
    why = stop_reason(ty)
    if not why:
        raise Refused(f"{ty} did not stop; it is scored")
    check()
    check_tag()
    mp = os.path.join(P.MANIFESTS, f"{ty}.json")
    meta_p = os.path.join(P.MODELS, f"{ty}.json")
    rec = _base(ty) | {"plan_name": P.NAMES[ty], "outcome": "validated_baseline", "reason": why, "means": None,
                       "lambda": json.load(open(meta_p))["lambda"] if os.path.exists(meta_p) else None,
                       "n_events": 0, "events": [], "manifest_sha256": sha(mp), "scored": False}
    write(ty, rec)
    print(ty, "validated_baseline:", why)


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
        P.no_battery_pause()
        guard.single_job()
        guard.wait(sys.argv[2])
        score(sys.argv[2])
