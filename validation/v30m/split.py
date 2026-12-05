"""
§2-§4, step 2 part 3: box QA, event types (rain), clusters, the train/test split and the box draw; writes
data/validation/manifests_30m/<type>.json.

Box QA (§2): permanent water = label permanent water or JRC occurrence >= 80 %; observed land = observed, on land
(MERIT) and not permanent water. A box counts with >= 50 flooded and >= 50 dry (observed land, not flooded) cells,
>= 60 % observed land and <= 50 % permanent water. Built-up share of a box (rain): GHSL built_surface, the epoch at or
before the event's year, area mean over the box. Boxes overlapping or within 1 km of a development-registry unit are
dropped before anything else.

The seeded draw (§2): CHOICE the boxes of an event (cluster) are walked in a seeded shuffle (seed 20261205, the
cluster's id mixed in) and the first 10 that count are kept; this is a uniform seeded draw from the counting boxes and
checks only the boxes it needs (one Earth Engine call each).

    python -m validation.v30m.split
"""
from __future__ import annotations

import json
import math
import os
import zlib

import numpy as np

from validation import grid as G
from validation import registry
from validation.v30m import labels as L
from validation.v30m import protocol as P

QA_DIR = os.path.join(P.CACHE, "qa")


def rng(key):
    return np.random.default_rng([P.SEED, zlib.crc32(key.encode())])


def lonlat_bounds(m):
    return G.lonlat_bounds({"crs": m["crs"], "transform": m["transform"], "shape": m["shape"]})


# ── Earth Engine reads (inputs for QA only; never a score) ─────────────
def lattice_built(boxes, year):
    """{box id: GHSL built share} for an event's boxes, one call per AOI lattice."""
    import ee
    from validation import inputs as I
    ep = P.ghsl_epoch(year)
    out = {}
    if ep is None:
        return {m["box"]: float("nan") for m in boxes}
    S = P.BOX_SIDE_M
    gh = ee.Image(f"{P.GHSL}/{ep}").select("built_surface")
    img = gh.divide(P.GHSL_CELL_M2).setDefaultProjection(gh.projection()) \
        .reduceResolution(ee.Reducer.mean(), bestEffort=False, maxPixels=4096).rename("b").toFloat()
    by = {}
    for m in boxes:
        by.setdefault(m["aoi"], []).append(m)
    for aoi, ms in by.items():
        x0s = {round(m["transform"][2] - m["i"] * S, 3) for m in ms}
        y0s = {round(m["transform"][5] - S - m["j"] * S, 3) for m in ms}
        minx, miny = min(x0s), min(y0s)
        nx, ny = max(m["i"] for m in ms) + 1, max(m["j"] for m in ms) + 1
        g = {"crs": ms[0]["crs"], "transform": [S, 0.0, minx, 0.0, -S, miny + ny * S], "shape": [ny, nx]}
        a = I.pixels(img, g, "30m ghsl lattice")["b"]
        for m in ms:
            v = float(a[ny - 1 - m["j"], m["i"]])
            out[m["box"]] = v if np.isfinite(v) and 0 <= v <= 1 else float("nan")
    return out


def box_inputs(m):
    """JRC occurrence (%) and the MERIT land mask on the box."""
    import ee
    from validation import inputs as I
    img = ee.Image.cat([ee.Image(I.P.JRC).select("occurrence").unmask(0).rename("o"),
                        ee.Image(I.P.MERIT).select("elv").mask().rename("land")]).toFloat()
    a = I.pixels(img, {"crs": m["crs"], "transform": m["transform"], "shape": m["shape"]}, "30m box qa")
    return a["o"], np.nan_to_num(a["land"], nan=0.0) > 0


def qa_box(m, f, o, pl):
    jrc, land = box_inputs(m)
    if not np.isfinite(jrc).all():
        return {"counts": False, "why": "JRC occurrence missing on part of the box"}
    perm = pl | (jrc >= P.JRC_PERMANENT_PCT)
    obsland = o & land & ~perm
    fl = f & obsland
    dry = obsland & ~f
    r = {"flooded": int(fl.sum()), "dry": int(dry.sum()), "observed_land": float(obsland.mean()),
         "perm_water": float(perm.mean())}
    why = []
    if r["flooded"] < P.MIN_FLOODED:
        why.append(f"{r['flooded']} flooded cells (50 needed)")
    if r["dry"] < P.MIN_DRY:
        why.append(f"{r['dry']} dry cells (50 needed)")
    if r["observed_land"] < P.MIN_OBSERVED_LAND:
        why.append(f"observed land {r['observed_land']:.2f} (0.60 needed)")
    if r["perm_water"] > P.MAX_PERM_WATER:
        why.append(f"permanent water {r['perm_water']:.2f} (at most 0.50)")
    return r | {"counts": not why, "why": "; ".join(why) or None}


class QA:
    """Cached per-box QA of one event."""

    def __init__(self, eid):
        self.eid = eid
        self.p = os.path.join(QA_DIR, f"{eid}.json")
        self.d = json.load(open(self.p)) if os.path.exists(self.p) else {"built": None, "box": {}}
        self.info, boxes = L.load(eid)
        self.boxes = {m["box"]: (m, f, o, pl) for m, f, o, pl in boxes}

    def save(self):
        os.makedirs(QA_DIR, exist_ok=True)
        json.dump(self.d, open(self.p + ".tmp", "w"), indent=0, sort_keys=True)
        os.replace(self.p + ".tmp", self.p)

    def built(self, year):
        if self.d["built"] is None:
            self.d["built"] = lattice_built([b[0] for b in self.boxes.values()], year)
            self.save()
        return self.d["built"]

    def box(self, bid):
        if bid not in self.d["box"]:
            self.d["box"][bid] = qa_box(*self.boxes[bid])
            self.save()
        return self.d["box"][bid]


# ── events, types, clusters ────────────────────────────────────────────
def registry_units():
    return json.load(open(registry.OUT))["units"]


def event_boxes(e, qa, units):
    """(boxes after the registry rule, registry-dropped ids)."""
    keep, drop = [], []
    for bid, (m, *_) in sorted(qa.boxes.items()):
        (drop if registry.hits(lonlat_bounds(m), units) else keep).append(bid)
    return keep, drop


def walk(order, qa_of, want, skip=lambda b: False):
    """The first `want` counting boxes in `order`; (kept, checked rows)."""
    kept, rows = [], []
    for bid in order:
        if len(kept) == want:
            break
        if skip(bid):
            rows.append({"box": bid, "skipped": "within 1 km of a training box"})
            continue
        r = qa_of(bid)
        rows.append({"box": bid, **r})
        if r["counts"]:
            kept.append(bid)
    return kept, rows


def near(a, b):
    import datetime as dt
    d = [dt.date.fromisoformat(x) for x in (*a["date"], *b["date"])]
    gap = max(0, (max(d[0], d[2]) - min(d[1], d[3])).days)
    return gap <= P.JOIN_DAYS and G.haversine_km(a["centre"], b["centre"]) <= P.JOIN_KM


def clusters(rows):
    n = len(rows)
    parent = list(range(n))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(n):
        for j in range(i):
            if near(rows[i], rows[j]):
                parent[root(i)] = root(j)
    out = {}
    for i in range(n):
        out.setdefault(root(i), []).append(rows[i])
    return [sorted(c, key=lambda r: r["id"]) for c in out.values()]


def build():
    from validation import guard
    cand = json.load(open(os.path.join(P.CACHE, "candidates.json")))
    log = json.load(open(os.path.join(P.CACHE, "labels_log.json")))
    units = registry_units()
    events, excluded = [], []
    qas = {}
    for e in cand["ems"] + cand["kuro_siwo"] + cand["sen1floods11"] + cand.get("plains", []):
        row = {k: e.get(k) for k in ("id", "source", "code", "name", "date", "date_source", "centre", "event_type",
                                      "event_type_source", "groups", "rain_text", "ice_text", "url")}
        if e.get("reasons") or not (e.get("type") or e.get("rain_text")):
            excluded.append(row | {"status": "excluded", "reasons": e.get("reasons") or [e.get("type_reason")]})
            continue
        lg = log.get(e["id"], {})
        if not lg.get("ok"):
            excluded.append(row | {"status": "excluded", "reasons": [f"label could not be read: {lg.get('error')}"]})
            continue
        qa = QA(e["id"])
        qas[e["id"]] = qa
        if qa.info.get("why"):
            excluded.append(row | {"status": "excluded", "reasons": [qa.info["why"]], "aois": qa.info.get("aois")})
            continue
        keep, drop = event_boxes(e, qa, units)
        row.update(aois=qa.info["aois"], n_label_boxes=len(qa.boxes), registry_dropped=drop,
                   overlap_dropped=qa.info.get("dropped_overlap", 0))
        year = int(row["date"][0][:4])
        ty, boxes, why = e.get("type"), keep, None
        if e.get("rain_text"):
            guard.wait(e["id"])
            b = qa.built(year)
            urban = [x for x in keep if np.isfinite(b.get(x, np.nan)) and b[x] >= P.BUILT_MIN]
            row["urban_boxes"] = len(urban)
            order = [urban[k] for k in rng(e["id"]).permutation(len(urban))]
            first, _ = walk(order, qa.box, 1)
            if first:
                ty, boxes = "pluvial", urban
            else:
                why = (f"rain text but no counting box >= 30 % built-up ({len(urban)} built-up label boxes)"
                       + ("" if ty else "; cause matches no group"))
        if ty and ty != "pluvial":
            guard.wait(e["id"])
            order = [boxes[k] for k in rng(e["id"]).permutation(len(boxes))]
            first, _ = walk(order, qa.box, 1)
            if not first:
                why = "no box counts"
                ty = None
        if not ty:
            excluded.append(row | {"status": "excluded", "reasons": [why or "cause matches no group"]})
            continue
        events.append(row | {"type": ty, "type_boxes": boxes})
    manifests = {}
    train_boxes = []
    plan = {}
    for ty in P.TYPES:
        evs = [r for r in events if r["type"] == ty]
        cs = clusters(evs)
        cid = {"+".join(r["id"] for r in c): c for c in cs}
        ids = sorted(cid)
        order = [ids[k] for k in np.random.default_rng(P.SEED).permutation(len(ids))]
        n = len(ids)
        if n >= P.TRAIN_MIN_CLUSTERS:
            test = order[:math.ceil(n / 2)]
        elif n >= P.MIN_CLUSTERS:
            test = list(order)
        else:
            test = []
        plan[ty] = {"clusters": cid, "order": order, "test": test,
                    "train": [k for k in order if k not in test] if n >= P.TRAIN_MIN_CLUSTERS else []}
    # draw: every training cluster first (any type), then test clusters away from every training box
    draws = {}
    for ty, pl in plan.items():
        for k in pl["train"]:
            draws[(ty, k)] = draw(k, pl["clusters"][k], qas, skip=lambda b: False)
    tb = []
    for (ty, k), d in draws.items():
        for bid in d["kept"]:
            ev = bid.split("#")[0]
            tb.append(lonlat_bounds(qas[ev].boxes[bid][0]))

    def near_train(bid):
        ev = bid.split("#")[0]
        bb = lonlat_bounds(qas[ev].boxes[bid][0])
        return any(G.bbox_gap_km(bb, t) < P.TEST_GAP_KM for t in tb)
    for ty, pl in plan.items():
        for k in pl["test"]:
            draws[(ty, k)] = draw(k, pl["clusters"][k], qas, skip=near_train)
    os.makedirs(P.MANIFESTS, exist_ok=True)
    for ty, pl in plan.items():
        n = len(pl["clusters"])
        recs = []
        for k in sorted(pl["clusters"]):
            split_ = "test" if k in pl["test"] else ("train" if k in pl["train"] else None)
            d = draws.get((ty, k))
            for r in pl["clusters"][k]:
                recs.append({kk: vv for kk, vv in r.items() if kk != "type_boxes"} | {
                    "cluster": k, "split": split_, "status": split_ or "unavailable",
                    "n_type_boxes": len(r["type_boxes"])})
        boxes = []
        for (t2, k), d in sorted(draws.items()):
            if t2 != ty:
                continue
            for bid in d["kept"]:
                ev = bid.split("#")[0]
                m = qas[ev].boxes[bid][0]
                boxes.append({"box": bid, "event": ev, "cluster": k, "split": "test" if k in pl["test"] else "train",
                              "crs": m["crs"], "transform": m["transform"], "shape": m["shape"],
                              "lonlat_bounds": lonlat_bounds(m), "label_sha256": m["label_sha256"],
                              **{x: qas[ev].d["box"][bid][x] for x in ("flooded", "dry", "observed_land",
                                                                       "perm_water")}})
        if n >= P.TRAIN_MIN_CLUSTERS:
            rule = f"{n} clusters (>= 6): the first {math.ceil(n / 2)} of the seeded shuffle are test, the rest training"
        elif n >= P.MIN_CLUSTERS:
            rule = f"{n} clusters (2-5): all are test; no training; the fixed v1/v3 method"
        else:
            rule = f"{n} qualifying cluster{'s' if n != 1 else ''} (2 are needed): {P.NAMES[ty]} is unavailable at 30 m"
        man = {"type": ty, "plan_name": P.NAMES[ty], "seed": P.SEED, "n_clusters": n, "split_rule": rule,
               "draw_order": pl["order"], "test_clusters": pl["test"], "train_clusters": pl["train"],
               "draws": {k: d for (t2, k), d in draws.items() if t2 == ty}, "records": recs, "boxes": boxes,
               "stop": None if n >= P.MIN_CLUSTERS else rule}
        manifests[ty] = man
        json.dump(man, open(os.path.join(P.MANIFESTS, f"{ty}.json"), "w"), indent=1, sort_keys=True)
        print(f"{ty}: {rule}; boxes test {sum(b['split'] == 'test' for b in boxes)} train "
              f"{sum(b['split'] == 'train' for b in boxes)}", flush=True)
    json.dump({"excluded_events": excluded, "no_candidates": cand["no_candidates"],
               "used_codes": cand["used_codes"]},
              open(os.path.join(P.MANIFESTS, "excluded.json"), "w"), indent=1, sort_keys=True)
    return manifests


def draw(k, evs, qas, skip):
    from validation import guard
    pool = sorted(b for r in evs for b in r["type_boxes"])
    order = [pool[i] for i in rng(k).permutation(len(pool))]

    def qa_of(bid):
        guard.wait(bid)
        return qas[bid.split("#")[0]].box(bid)
    kept, rows = walk(order, qa_of, P.MAX_BOXES, skip)
    return {"kept": kept, "checked": rows, "n_pool": len(pool)}


if __name__ == "__main__":
    from validation import guard
    guard.single_job()
    guard.ee_init()
    build()
