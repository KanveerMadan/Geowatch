"""
The v3 evaluator (FLOOD_V3_PLAN.md §1, §6 steps 4-5). Scores a type once and writes results_v3/<type>.json.

    python -m validation.v3.evaluate lock            # before the tag: write validation/v3/lock.json
    python -m validation.v3.evaluate check
    python -m validation.v3.evaluate score ice_jam
    python -m validation.v3.evaluate stopped <type>  # a type that stopped before a test: its record, no score

It refuses to score if a locked file differs from the lock, if the tag `flood-v3-lock` is not on the remote, or if the
type already has a v3 record.
"""
from __future__ import annotations

import datetime as dt
import glob
import json
import os
import subprocess
import sys

import numpy as np

from validation.evaluate import content_sha, event_auc, sha
from validation.v3 import protocol as P

LOCK = os.path.join(P.ROOT, "validation", "v3", "lock.json")
TAG = "flood-v3-lock"
GROUPS = {
    "plan": ["FLOOD_V3_PLAN.md"],
    "thresholds": ["validation/v3/protocol.py", "validation/protocol.py", "validation/v2/protocol.py"],
    "manifests": ["data/validation/manifests_v3/*.json", "data/validation/manifests/registry.json"],
    "methods": ["validation/v3/methods.py", "validation/v3/area.py", "validation/methods/common.py",
                "validation/methods/forcing.py", "validation/methods/routing.py",
                "validation/methods/embankment_dam_breach.py", "validation/methods/debris_flow_glof.py",
                "validation/chips.py", "validation/inputs.py", "validation/grid.py"],
    "evaluator": ["validation/v3/evaluate.py", "validation/v3/manifests.py", "validation/v3/dam_events.py",
                  "validation/v3/product_check.py", "validation/v3/dev_m7.py", "validation/evaluate.py",
                  "validation/guard.py", "tests/test_flood_v3.py"],
    "checks": ["validation/v3/product_check.json", "validation/v3/dev_m7.json"],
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
        raise Refused("the v3 lock tag is not pushed")
    if subprocess.run(["git", "-C", P.ROOT, "merge-base", "--is-ancestor", t, "HEAD"]).returncode:
        raise Refused("HEAD does not contain the v3 lock")
    if json.loads(_git("show", f"{TAG}:validation/v3/lock.json")) != json.load(open(LOCK)):
        raise Refused("validation/v3/lock.json differs from the tagged one")
    return t


# ── decision (rule 3; v1's semantics) ───────────────────────────────────
def decide(rows, name):
    n = len(rows)
    if n < P.MIN_EVENTS:
        return "unavailable", (f"{n} independent event cluster{'s' if n != 1 else ''} with every input and 50 flooded "
                               f"and 50 dry cells, {P.MIN_EVENTS} are needed"), None
    mc, mb = (float(np.mean([r[k] for r in rows])) for k in ("method_auc", "elevation_auc"))
    means = {"method": mc, "elevation": mb}
    if mc >= P.MEAN_AUC_MIN and mc > mb:
        return "validated", f"the method's mean AUC {mc:.3f} over {n} events reaches 0.70 and beats plain elevation ({mb:.3f})", means
    if mb >= P.MEAN_AUC_MIN:
        return "validated_baseline", (f"plain elevation's mean AUC {mb:.3f} over {n} events reaches 0.70 and the method "
                                      f"({mc:.3f}) does not beat it"), means
    return "unavailable", f"mean AUC below 0.70 over {n} events: method {mc:.3f}, plain elevation {mb:.3f}", means


# ── M8 ice jam ──────────────────────────────────────────────────────────
JAM_DIR = os.path.join(P.CACHE, "jam")


def jam_for(r, g):
    """The jam-site score of a test event, built once after the lock (one unchanged retry of a failed read)."""
    from validation.v3 import methods as V
    p = os.path.join(JAM_DIR, f"{r['id']}.npy")
    if not os.path.exists(p):
        os.makedirs(JAM_DIR, exist_ok=True)
        err = None
        for _ in (1, 2):
            try:
                j = V.jam_on_grid(g)
                np.save(p + ".tmp.npy", np.asarray(j, np.float64))
                os.replace(p + ".tmp.npy", p)
                err = None
                break
            except Exception as ex:      # noqa: BLE001
                err = f"{type(ex).__name__}: {str(ex)[:160]}"
        if err:
            return None, err
    return np.load(p), None


def score_ice(man):
    from validation import chips
    from validation import protocol as P1
    from validation.v3 import methods as V
    rows, unavailable, labels = [], {}, {}
    for r in sorted((r for r in man["records"] if r["status"] == "test"), key=lambda r: r["id"]):
        e = {"id": r["id"], "source": r["source"], "began": r["date"][0], "ended": r["date"][1]}
        lab, why = chips.label(e)
        if lab is None or lab["sha256"] != r["label_sha256"]:
            raise Refused(f"{r['id']}: label differs from the manifest ({why})")
        c = chips.chip("fluvial", e, lab)
        if chips.chip_sha(c) != r["chip_sha256"]["fluvial"]:
            raise Refused(f"{r['id']}: inputs differ from the manifest")
        elev = np.asarray(c["elevation_m"], np.float64)
        ok = np.asarray(c["land"], bool) & np.isfinite(elev)
        if "jrc_pct" in c:
            j = c["jrc_pct"]
            ok &= np.isfinite(j) & (np.nan_to_num(j, nan=100.0) < P1.JRC_PERMANENT_PCT)
        jam, err = jam_for(r, lab["grid"])
        if jam is None:
            unavailable[r["id"]] = f"unavailable: the jam-site score could not be read ({err})"
            continue
        ok &= np.isfinite(jam)
        s = np.where(ok, V.ice_candidate(np.where(ok, elev, np.nan), np.where(ok, jam, np.nan)), np.nan)
        b = np.where(ok, -elev, np.nan)
        a = event_auc([(s, b, lab["flooded"] & ok, lab["dry"] & ok)])
        if a is None:
            unavailable[r["id"]] = "unavailable: fewer than 50 flooded or 50 dry cells with every input"
            continue
        rows.append({"event": r["id"], "cluster": r["cluster"], "date": r["date"], "cause": r["cause"],
                     "flooded": a["flooded"], "dry": a["dry"], "method_auc": a["candidate_auc"],
                     "elevation_auc": a["baseline_auc"], "jam_cells_nonzero": int((jam[ok] > 0).sum()),
                     "jam_sha256": sha(os.path.join(JAM_DIR, f"{r['id']}.npy"))})
        labels[r["id"]] = r["label_sha256"]
        print(json.dumps(rows[-1]), flush=True)
    return rows, unavailable, labels


# ── records ─────────────────────────────────────────────────────────────
def _base(ty):
    return {"type": ty, "plan_name": P.NAMES[ty], "protocol": "FLOOD_V3_PLAN.md", "lock_tag": TAG,
            "lock_commit": _git("rev-list", "-n", "1", TAG), "commit": _git("rev-parse", "HEAD"),
            "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "manifest_sha256": sha(os.path.join(P.MANIFESTS, f"{ty}.json"))}


def write(ty, rec):
    p = os.path.join(P.RESULTS, f"{ty}.json")
    if os.path.exists(p):
        raise Refused(f"{ty} already has a v3 record; each type is scored once")
    rec["result_sha256"] = content_sha(rec)
    os.makedirs(P.RESULTS, exist_ok=True)
    json.dump(rec, open(p, "w"), indent=1, sort_keys=True)
    return p


def score(ty):
    if ty != "ice_jam":
        raise Refused(f"{ty} has no test in v3 (it stopped at step 1)")
    if os.path.exists(os.path.join(P.RESULTS, f"{ty}.json")):
        raise Refused(f"{ty} already has a v3 record; each type is scored once")
    check()
    check_tag()
    man = json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json")))
    if man.get("stop"):
        raise Refused(f"{ty} stopped: {man['stop']}")
    pc = json.load(open(os.path.join(P.ROOT, "validation", "v3", "product_check.json")))[ty]
    if not pc.get("ok"):
        raise Refused(f"{ty}: the product check failed ({pc.get('reason')})")
    rows, unavailable, labels = score_ice(man)
    outcome, reason, means = decide(rows, P.NAMES[ty])
    rec = _base(ty) | {"outcome": outcome, "reason": reason, "means": means, "n_events": len(rows), "events": rows,
                       "unavailable_events": unavailable, "label_sha256": labels, "split": man.get("method"),
                       "method": "z(-elevation) + z(jam-site score): the largest channel bend or narrowing on the "
                                 "MERIT Hydro river line within 5 km downstream, for cells within 2 km of the channel",
                       "baseline": "plain elevation (-elevation)", "product_check": pc,
                       "v1_record": "results/ice_jam.json"}
    write(ty, rec)
    print(json.dumps({k: rec[k] for k in ("type", "outcome", "reason", "means", "n_events")}, indent=1))
    return rec


def stopped(ty):
    man = json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json")))
    if not man.get("stop"):
        raise Refused(f"{ty} did not stop; it is scored")
    check()
    check_tag()
    v1 = {"compound": "results/compound.json", "embankment_dam_breach": "results/embankment_dam_breach.json"}[ty]
    rec = _base(ty) | {"outcome": "unavailable", "reason": man["stop"], "means": None, "n_events": 0, "events": [],
                       "scored": False, "v1_record": v1}
    if ty == "embankment_dam_breach":
        rec["development_check"] = json.load(open(os.path.join(P.ROOT, "validation", "v3", "dev_m7.json")))
    write(ty, rec)
    print(ty, "unavailable:", man["stop"])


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
        guard.ee_init()
        score(sys.argv[2])
