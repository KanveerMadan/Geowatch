"""
FLOOD_V21_PLAN.md (v2 §2 and §4 step 1): pools, clusters and the train/test split, from the v1 manifests' metadata only (ids, dates, centres
and boxes). No label, chip or score is opened here.

    python -m validation.v21.split
"""
from __future__ import annotations

import json
import os

import numpy as np

from validation import grid as G
from validation import manifests as M1
from validation import protocol as P1
from validation.v21 import protocol as P


def v1_manifest(ty):
    return json.load(open(os.path.join(P1.MANIFESTS, f"{ty}.json")))


def clusters(rows):
    """Any two events within 7 days and 500 km are one cluster, whatever their source (single linkage)."""
    n = len(rows)
    parent = list(range(n))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(n):
        for j in range(i):
            if M1.near(rows[i], rows[j]):
                parent[root(i)] = root(j)
    out = {}
    for i in range(n):
        out.setdefault(root(i), []).append(rows[i])
    return [sorted(c, key=lambda r: r["id"]) for c in out.values()]


def cid(c):
    return "+".join(r["id"] for r in c)


def eligible(r):
    """(ok, reason): rule 5 on the required inputs, decided from the event date alone. v2.1: feature 7 is GHSL
    built-up, the epoch at or just before the event's year (2000, 2005, 2010, 2015, 2020)."""
    if P.ghsl_epoch(int(r["date"][0][:4])) is None:
        return False, (f"required input not available: GHSL built-up share (feature 7) has no epoch at or before "
                       f"{r['date'][0][:4]} (first epoch {P.GHSL_EPOCHS[0]})")
    return True, None


def gap_ok(test_boxes, train_boxes):
    return all(G.bbox_gap_km(a, b) >= P.TEST_GAP_KM for a in test_boxes for b in train_boxes)


def split(ty):
    v1 = v1_manifest(ty)
    recs = v1["records"]
    pool = [r for r in recs if r["status"] in ("used", "not drawn")]
    cs = clusters(pool)
    by = {cid(c): c for c in cs}
    ids = sorted(by)
    order = [ids[k] for k in np.random.default_rng(P.SEED).permutation(len(ids))]
    elig = {r["id"]: eligible(r) for r in pool}
    has_v1 = {k: any(r["status"] == "used" for r in by[k]) for k in ids}
    has_elig = {k: any(elig[r["id"]][0] for r in by[k]) for k in ids}
    test, skipped = [], {}
    for k in order:
        if len(test) == P.N_TEST:
            break
        if has_v1[k]:
            continue
        if not has_elig[k]:
            skipped[k] = "no event of the cluster has every required input"
            continue
        # CHOICE: "training box" = every box of every cluster not taken for test (excluded events included)
        tb = [r["box"] for r in by[k] if elig[r["id"]][0]]
        train_boxes = [r["box"] for j in ids if j != k and j not in test for r in by[j]]
        if not gap_ok(tb, train_boxes):
            skipped[k] = "a box is within 1 km of a training box"
            continue
        test.append(k)
    rows = []
    for k in ids:
        split_ = "test" if k in test else "train"
        for r in by[k]:
            ok, why = elig[r["id"]]
            reasons = [] if ok else [why]
            if split_ == "train" and k in skipped:
                reasons.append(f"cluster not taken for test: {skipped[k]}")
            rows.append({"id": r["id"], "source": r["source"], "url": r.get("url"), "date": r["date"],
                         "cause": r.get("cause"), "centre": r["centre"], "box": r["box"],
                         "label_sha256": r["label_sha256"], "chip_sha256": r.get("chip_sha256"),
                         "v1_status": r["status"], "v1_event": r.get("event"), "cluster": k, "split": split_,
                         "status": split_ if ok else "excluded", "reasons": reasons})
    for r in recs:
        if r["status"] == "excluded":
            rows.append({"id": r["id"], "source": r["source"], "url": r.get("url"), "date": r["date"],
                         "cause": r.get("cause"), "box": r.get("box"), "v1_status": "excluded", "cluster": None,
                         "split": None, "status": "excluded", "reasons": [f"not in the pool (v1 QA): {r['reason']}"]})
    n_test_events = sum(r["status"] == "test" for r in rows)
    out = {"type": ty, "plan_name": P.NAMES[ty], "seed": P.SEED, "n_test_target": P.N_TEST, "join_days": P.JOIN_DAYS,
           "join_km": P.JOIN_KM, "v1_manifest": f"data/validation/manifests/{ty}.json",
           "v1_manifest_sha256": M1_sha(ty), "n_pool_events": len(pool), "n_clusters": len(ids),
           "draw_order": order, "test_clusters": test, "skipped_for_test": skipped,
           "n_test_clusters": len(test), "n_test_events": n_test_events,
           "n_train_clusters": sum(1 for k in ids if k not in test and any(elig[r['id']][0] for r in by[k])),
           "n_train_events": sum(r["status"] == "train" for r in rows), "records": rows}
    if ty == "pluvial":
        # §2.4: training gets v1's 3 events; the FloodNet storms failed v1's rules (listed in the v1 manifest)
        out["floodnet"] = v1.get("floodnet", [])
    if len(test) < P.MIN_EVENTS:
        out["stop"] = (f"{len(test)} test cluster{'s' if len(test) != 1 else ''} remain after the split, "
                       f"{P.MIN_EVENTS} are needed; the type stays validated_baseline and no model is trained")
    return out


def M1_sha(ty):
    from validation.evaluate import sha
    return sha(os.path.join(P1.MANIFESTS, f"{ty}.json"))


def main():
    os.makedirs(P.MANIFESTS, exist_ok=True)
    for ty in P.TYPES:
        m = split(ty)
        json.dump(m, open(os.path.join(P.MANIFESTS, f"{ty}.json"), "w"), indent=1, sort_keys=True)
        print(f"{ty}: pool {m['n_pool_events']} events in {m['n_clusters']} clusters; test {m['n_test_clusters']} "
              f"clusters / {m['n_test_events']} events; train {m['n_train_clusters']} clusters / "
              f"{m['n_train_events']} events; skipped {len(m['skipped_for_test'])}"
              + (f"; STOP: {m['stop']}" if m.get("stop") else ""))


if __name__ == "__main__":
    main()
