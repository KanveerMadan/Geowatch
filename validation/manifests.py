"""
Event manifests by §3a (deterministic). No score is computed here: only dates, causes, boxes, label counts and
whether the inputs exist.

    python -m validation.manifests <type>|all
"""
from __future__ import annotations

import importlib
import json
import os
import sys

import numpy as np

from validation import chips, ems, gfd, guard, m3, registry, scenario
from validation import grid as G
from validation import protocol as P

LICENCE = {"GFD v1": "CC BY-NC 4.0", "Copernicus EMS": "Copernicus EMS open data (free, attribution)",
           "S1v3": "GeoWatch label from Copernicus Sentinel-1 (free, attribution)"}
NAMES = {"waterlogging": "M3", "fluvial": "M1", "coastal": "M5", "flash_flood": "M4", "snowmelt": "M8 snowmelt",
         "pluvial": "M2", "embankment_dam_breach": "M7", "debris_flow_glof": "M6"}


def method(ty):
    return importlib.import_module(f"validation.methods.{ty}")


def candidates(ty):
    if ty == "pluvial":
        return [e for e in ems.activations() if e["rain_text"]]
    out = [e for e in gfd.events() if e["group"] == ty]
    if ty == "coastal":                 # §4 M5: GFD events only
        return out
    out += [e for e in ems.activations() if e["group"] == ty and not e["rain_text"]]
    return out


def qa(ty, e, units):
    """(row, pass?). Every check of §3a.4, in order; the first failure is the reason."""
    row = {"id": e["id"], "source": e["source"], "url": e["url"], "date": [e["began"], e["ended"]],
           "cause": e["cause"], "licence": LICENCE[e["source"]], "box": None, "qa": "excluded", "reason": None,
           "label_sha256": None, "status": "excluded"}
    lab, why = chips.label(e)
    if lab is None:
        row["reason"] = why
        return row
    row.update(box=[round(v, 5) for v in G.lonlat_bounds(lab["grid"])], centre=lab["centre"],
               label_sha256=lab["sha256"], counts={"flooded": int(lab["flooded"].sum()), "dry": int(lab["dry"].sum())})
    if e["began"] > e["ended"]:
        row["reason"] = "wrong date"
        return row
    if min(row["counts"].values()) < P.MIN_FLOODED:
        row["reason"] = "fewer than 50 flooded or 50 dry cells"
        return row
    h = registry.hits(row["box"], units)
    if h:
        row["reason"] = f"development registry: overlaps or within 1 km of {h[0]}" + (f" (+{len(h) - 1})" if len(h) > 1 else "")
        return row
    guard.wait(e["id"])
    try:
        if ty == "pluvial":
            from validation import inputs as I
            row["built_share"] = I.built_share(lab["grid"], int(e["began"][:4]))
            if row["built_share"] is None:
                row["reason"] = "built-up share could not be read"
                return row
            if row["built_share"] < P.BUILT_MIN:
                row["reason"] = f"box {row['built_share']:.0%} built-up, below 30%"
                return row
        c = chips.chip(ty, e, lab)
    except Exception as ex:          # noqa: BLE001
        row["reason"] = f"{chips.MISSING}: {type(ex).__name__} {str(ex)[:100]}"
        row["input_error"] = True
        return row
    ok, why = chips.usable(ty, c, lab, method(ty))
    if ok is None:
        row["reason"] = why
        return row
    row["counts_usable"] = {"flooded": int((lab["flooded"] & ok).sum()), "dry": int((lab["dry"] & ok).sum())}
    if min(row["counts_usable"].values()) < P.MIN_FLOODED:
        row["reason"] = "fewer than 50 flooded or 50 dry cells with every required input"
        return row
    row.update(qa="pass", chip_sha256=chips.chip_sha(c), status="qualifying")
    return row


def near(a, b):
    import datetime as dt
    d = [dt.date.fromisoformat(x) for x in (*a["date"], *b["date"])]
    gap = max(0, (max(d[0], d[2]) - min(d[1], d[3])).days)
    return gap <= P.JOIN_DAYS and G.haversine_km(a["centre"], b["centre"]) <= P.JOIN_KM


def join(rows):
    """Records from different sources within 7 days and 500 km are one event. Same-source pairs stay separate (the
    plan's rule); their number is reported."""
    ev = [[r] for r in rows]
    changed = True
    while changed:
        changed = False
        for i in range(len(ev)):
            for j in range(i + 1, len(ev)):
                if any(a["source"] != b["source"] and near(a, b) for a in ev[i] for b in ev[j]):
                    ev[i] += ev.pop(j)
                    changed = True
                    break
            if changed:
                break
    pairs = sum(near(a, b) for i, a in enumerate(rows) for b in rows[:i] if a["source"] == b["source"])
    return ev, int(pairs)


def draw(events):
    """Seeded shuffle of the sorted event ids; the first 20 are used."""
    ids = sorted("+".join(sorted(r["id"] for r in e)) for e in events)
    by = {"+".join(sorted(r["id"] for r in e)): e for e in events}
    order = [ids[k] for k in np.random.default_rng(P.SEED).permutation(len(ids))]
    for k, i in enumerate(order):
        for r in by[i]:
            r["event"], r["status"] = i, "used" if k < P.CAP else "not drawn"
    return order


def classification(ty):
    units = json.load(open(registry.OUT))["units"]
    rows = []
    for e in candidates(ty):
        rows.append(qa(ty, e, units))
        print(rows[-1]["id"], rows[-1]["qa"], rows[-1]["reason"], flush=True)
    good = [r for r in rows if r["qa"] == "pass"]
    events, pairs = join(good)
    order = draw(events)
    extra = {}
    if ty == "pluvial":
        d = json.load(open(os.path.join(m3.R3, "results", "reserve_r3.json")))
        extra["floodnet"] = [{"id": f"floodnet_{s['peak_day']}", "source": "FloodNet", "date": s["window"], "status": "excluded",
                              "reason": "development registry: every FloodNet sensor box is a round-3 New York box; and an 8 km "
                                        "box cannot hold 50 flooded sensor cells"} for s in d["floodnet_storms"]]
    return {"type": ty, "plan_name": NAMES[ty], "seed": P.SEED, "cap": P.CAP, "n_candidates": len(rows),
            "n_qualifying_events": len(events), "same_source_near_pairs_left_separate": pairs, "draw_order": order,
            "records": rows, **extra}


def waterlogging():
    from validation.methods import waterlogging as W
    rows = []
    model = None
    for u in m3.units():
        n = u["unit"]
        r = {"id": n, "event": u["storm"], "source": "round-3 Sentinel-1 v3", "url": "https://dataspace.copernicus.eu/",
             "search_square": u["square"], "date": [u["peak"], u["image"]], "cause": "seasonal plains waterlogging", "box": None,
             "licence": LICENCE["S1v3"], "qa": "excluded", "status": "excluded", "reason": None, "label_sha256": None}
        rows.append(r)
        tp, wp = m3.paths(n)
        if not (os.path.exists(tp) and os.path.exists(wp)):
            r["reason"] = "no usable label table in the cache (too few flooded or dry cells, or the label was refused)"
            continue
        t = m3.table(n)
        r["box"] = [round(v, 5) for v in G.lonlat_bounds(t["grid"])]
        trained, other = m3.near(t["grid"])
        if trained:
            r["reason"] = f"within 1 km of training unit {trained[0]}"
            continue
        if other:
            r["reason"] = f"development registry: overlaps or within 1 km of {other[0]}"
            continue
        r.update(label_sha256=t["label_sha256"], input_sha256=t["sha256"])
        model = model or W.load()
        need = [f for f in model["feats"] if f not in W.STRUCTURAL]
        v = {f: (t["X"][:, t["F"].index(f)] if f in t["F"] else t["ev"][f]) for f in need}
        gone = [f for f in need if not np.isfinite(v[f]).any()]
        if gone:
            r["reason"] = f"{chips.MISSING}: {', '.join(gone)}"
            continue
        guard.wait(n)
        try:
            d, c, k = m3.canals_strict(t["grid"], m3.plain(n))
        except Exception as ex:          # noqa: BLE001
            r["reason"] = f"canal look-up failed: {type(ex).__name__} {str(ex)[:80]}"
            continue
        r["canal_features"] = k
        if not (np.allclose(d, t["ev"]["wl_canal_dist_m"], atol=1) and np.allclose(c, t["ev"]["wl_canal_len_250"], atol=1)):
            r["reason"] = "the cached canal layers do not match a successful look-up"
            continue
        ok = np.isfinite(np.stack([v[f] for f in need], 1)).all(1) & np.isfinite(t["X"][:, t["F"].index("elev_glo30")])
        r["counts"] = {"flooded": int((t["y"] == 1).sum()), "dry": int((t["y"] == 0).sum())}
        r["counts_usable"] = {"flooded": int(((t["y"] == 1) & ok).sum()), "dry": int(((t["y"] == 0) & ok).sum())}
        if min(r["counts_usable"].values()) < P.MIN_FLOODED:
            r["reason"] = "fewer than 50 flooded or 50 dry cells"
            continue
        r.update(qa="pass", status="qualifying")
        print(n, "pass", k, flush=True)
    good = [r for r in rows if r["qa"] == "pass"]
    ev = {}
    for r in good:
        ev.setdefault(r["event"], []).append(r)
    ids = sorted(ev)
    order = [ids[k] for k in np.random.default_rng(P.SEED).permutation(len(ids))]
    for k, i in enumerate(order):
        for r in ev[i]:
            r["status"] = "used" if k < P.CAP else "not drawn"
    return {"type": "waterlogging", "plan_name": "M3", "seed": P.SEED, "cap": P.CAP, "n_candidates": len(rows),
            "n_qualifying_events": len(ids), "draw_order": order, "model_sha256": W.MODEL_SHA,
            "statement": "The round-3 labels for these units were built and their cell counts read before this plan, "
                         "but no model was ever compared with them.", "records": rows}


def scenario_manifest(ty):
    st = json.load(open(os.path.join(scenario.FOOT, "settlements.json")))["events"]
    units = json.load(open(registry.OUT))["units"]
    rows = []
    for ev, e in scenario.EVENTS.items():
        if e["type"] != ty:
            continue
        f = scenario.footprint(ev)["properties"]
        g = scenario.domain(ev)
        box = [round(v, 5) for v in G.lonlat_bounds(g)]
        h = registry.hits(box, units)
        rows.append({"id": ev, "event": ev, "name": e["name"], "source": f["citation"], "url": f["url"],
                     "licence": f["licence"], "date": [e["date"], e["date"]], "cause": ty, "box": box, "grid": g,
                     "inputs": {k: v for k, v in e.items() if k not in ("type", "name", "date")},
                     "note": f.get("note"), "reference_sha256": scenario.geometry_sha(ev),
                     "source_file_sha256": f["source_sha256"], "settlements": st[ev]["places"], "osm_base": st[ev]["base"],
                     "qa": "excluded" if h else "pass", "reason": f"development registry: {h[0]}" if h else None,
                     "status": "excluded" if h else "used"})
    for i, name, d, why in scenario.EXCLUDED[ty]:
        rows.append({"id": i, "event": i, "name": name, "date": [d, d], "qa": "excluded", "status": "excluded",
                     "reason": why, "box": None, "reference_sha256": None})
    return {"type": ty, "plan_name": NAMES[ty], "seed": P.SEED, "cap": P.CAP, "n_candidates": len(rows),
            "n_qualifying_events": sum(r["status"] == "used" for r in rows), "records": rows}


def build(ty):
    if ty == "waterlogging":
        m = waterlogging()
    elif ty in P.SCENARIO:
        m = scenario_manifest(ty)
    else:
        m = classification(ty)
    os.makedirs(P.MANIFESTS, exist_ok=True)
    p = os.path.join(P.MANIFESTS, f"{ty}.json")
    json.dump(m, open(p, "w"), indent=1, sort_keys=True)
    print("==", ty, m["n_candidates"], "candidates,", m["n_qualifying_events"], "qualifying events", flush=True)


if __name__ == "__main__":
    guard.single_job()
    want = sys.argv[1]
    if want not in P.SCENARIO + ("waterlogging",):
        guard.ee_init()
    for t in (P.ORDER if want == "all" else (want,)):
        build(t)
