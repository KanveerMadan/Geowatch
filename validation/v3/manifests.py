"""
FLOOD_V3_PLAN.md §6 step 1: the M9 Compound and M8 Ice jam manifests (data/validation/manifests_v3/). No score is
computed here: only causes, dates, boxes, label counts, whether the inputs exist, clusters and the split.

    python -m validation.v3.manifests harvest      # GFD labels of the candidates (v1's cutter, v1's cache)
    python -m validation.v3.manifests compound|ice_jam
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import urllib.request
import zipfile

import numpy as np

from validation import chips, ems, gfd, guard, registry
from validation import grid as G
from validation import protocol as P1
from validation.v2 import split as S2
from validation.v3 import protocol as P

LICENCE = {"GFD v1": "CC BY-NC 4.0", "Copernicus EMS": "Copernicus EMS open data (free, attribution)"}
V1_TYPES = ("fluvial", "coastal", "flash_flood", "snowmelt", "pluvial", "waterlogging", "embankment_dam_breach",
            "debris_flow_glof")
V2_TYPES = ("fluvial", "flash_flood", "snowmelt", "pluvial")


# ── candidates (metadata only) ─────────────────────────────────────────
def compound_candidates():
    """§3: GFD / EMS events whose cause matches two or more v1 groups."""
    out = [e for e in gfd.events() if (e["group_reason"] or "").startswith("ambiguous")]
    out += [e for e in ems.activations() if (e["group_reason"] or "").startswith("ambiguous")]
    for e in out:
        e["groups"] = P1.groups_of(e["cause"])
    return out


def ice_candidates():
    """§4: GFD events whose cause matches "ice"; EMS activations (2022+) whose text says ice jam. EMS activations that
    mention ice in any other way are listed with the reason they are not ice-jam activations."""
    out = [e for e in gfd.events() if P.ICE_KEYWORD in (e["cause"] or "").lower()]
    for a in ems.activations():
        r = json.load(open(os.path.join(ems.DIR, f"{a['code']}.json")))["results"][0]
        text = f"{a['cause']} {r.get('name') or ''} {r.get('reason') or ''}".lower()
        import re
        if any(k in text for k in P.EMS_ICE_TEXT):
            out.append(a | {"ems_text": text[:300]})
        elif re.search(r"\bice\b", text):
            out.append(a | {"ems_text": text[:300], "not_ice_jam": True})
    return out


def prefilter(ty, e):
    """Metadata-only exclusions decided before any label is read; None when the event goes on to QA."""
    if ty == "compound":
        if "dam_breach" in e["groups"]:
            return ("a component (dam breach) ships no classification method, so the average of the components' "
                    "methods is undefined (rule 7; protocol CHOICE)")
        if "fluvial" in e["groups"] and int(e["began"][:4]) < P.DW_FIRST_YEAR:
            return ("required input not available: the river component is the v2 model, whose built-up share (Dynamic "
                    f"World, the event year) has no year before {P.DW_FIRST_YEAR}")
    if ty == "ice_jam" and e.get("not_ice_jam"):
        return f"not an ice-jam activation: the EMS text gives \"{e['ems_text'][:160]}\""
    return None


# ── labels: v1's GFD cutter for events v1 did not harvest ──────────────
def harvest(ids):
    guard.single_job()
    os.makedirs(P1.LABELS, exist_ok=True)
    for e in gfd.events():
        if e["id"] not in ids or os.path.exists(gfd.chip_path(e)):
            continue
        guard.wait(e["id"])
        for attempt in (1, 2):              # rule 2: one unchanged retry of a download failure
            try:
                with tempfile.TemporaryDirectory(dir=P1.CACHE) as tmp:
                    zp = os.path.join(tmp, "e.zip")
                    req = urllib.request.Request(e["url"], headers={"User-Agent": "research-client"})
                    with urllib.request.urlopen(req, timeout=300) as r, open(zp, "wb") as fh:
                        while chunk := r.read(1 << 20):
                            fh.write(chunk)
                    sha = hashlib.sha256(open(zp, "rb").read()).hexdigest()
                    with zipfile.ZipFile(zp) as z:
                        tifs = [n for n in z.namelist() if n.lower().endswith(".tif")]
                    if not tifs:
                        raise ValueError("no raster in the zip")
                    res = gfd._cut([f"/vsizip/{zp}/{t}" for t in sorted(tifs)])
                meta = {"event": e["id"], "zip_sha256": sha, "why": res.get("why"), "centre": res.get("centre"),
                        "patch_cells": res.get("patch_cells"), "grid": res.get("grid"), "nodata": res.get("nodata")}
                arr = {k: res[k] for k in ("flooded", "clear_perc", "perm") if k in res}
                np.savez_compressed(gfd.chip_path(e) + ".tmp.npz", meta=np.array(json.dumps(meta)), **arr)
                os.replace(gfd.chip_path(e) + ".tmp.npz", gfd.chip_path(e))
                print(e["id"], "harvested", res.get("why") or res.get("patch_cells"), flush=True)
                break
            except Exception as ex:          # noqa: BLE001
                print("FAILED", attempt, e["id"], type(ex).__name__, str(ex)[:160], flush=True)


# ── QA (v1's §3a.4 checks, in order) ───────────────────────────────────
def chip_types(ty, e):
    """The v1 chips whose usable cells the event needs: each component's shipped method (compound) or the terrain
    chip (ice jam). Elevation-only components need only the baseline's inputs, which every chip holds."""
    if ty == "ice_jam":
        return ["fluvial"]                 # terrain chip (elevation, land); the jam score is built at scoring
    need = []
    for g in e["groups"]:
        s = P.SHIPS[g]
        if s == "coastal_m5":
            need.append("coastal")
        elif s == "river_v2":
            need.append("fluvial")          # v2 scored the river model on v1's fluvial usable cells
    return need or ["fluvial"]


def qa(ty, e, units):
    import importlib
    row = {"id": e["id"], "source": e["source"], "url": e["url"], "date": [e["began"], e["ended"]],
           "cause": e["cause"], "licence": LICENCE[e["source"]], "box": None, "centre": None, "qa": "excluded",
           "reason": None, "label_sha256": None, "status": "excluded"}
    if ty == "compound":
        row["components"] = {g: P.SHIPS[g] for g in e["groups"]}
        row["candidate_is_elevation"] = all(P.SHIPS[g] == "elevation" for g in e["groups"])
    why = prefilter(ty, e)
    if why:
        row["reason"] = why
        return row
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
    ok = None
    row["chip_sha256"] = {}
    for ct in chip_types(ty, e):
        guard.wait(e["id"])
        try:
            c = chips.chip(ct, e, lab)
        except Exception as ex:          # noqa: BLE001
            row["reason"] = f"{chips.MISSING}: {type(ex).__name__} {str(ex)[:100]}"
            row["input_error"] = True
            return row
        if ty == "ice_jam":
            u = np.asarray(c["land"], bool) & np.isfinite(c["elevation_m"])
            if "jrc_pct" in c:
                j = c["jrc_pct"]
                u &= np.isfinite(j) & (np.nan_to_num(j, nan=100.0) < P1.JRC_PERMANENT_PCT)
            w = None
        else:
            u, w = chips.usable(ct, c, lab, importlib.import_module(f"validation.methods.{ct}"))
        if u is None:
            row["reason"] = f"{ct} component: {w}"
            return row
        ok = u if ok is None else ok & u
        row["chip_sha256"][ct] = chips.chip_sha(c)
    row["counts_usable"] = {"flooded": int((lab["flooded"] & ok).sum()), "dry": int((lab["dry"] & ok).sum())}
    if min(row["counts_usable"].values()) < P.MIN_FLOODED:
        row["reason"] = "fewer than 50 flooded or 50 dry cells with every required input"
        return row
    row.update(qa="pass", status="qualifying")
    return row


# ── every event v1 or v2 used (rule 6) and every training / development box (rule 5) ──
def seen_records():
    out = []
    for t in V1_TYPES:
        for r in json.load(open(os.path.join(P1.MANIFESTS, f"{t}.json")))["records"]:
            if r["status"] == "used" and r.get("box"):
                out.append({"id": f"v1:{t}:{r['id']}", "source": f"v1 {t} ({r.get('source', '')})", "date": r["date"],
                            "box": r["box"], "centre": r.get("centre") or centre_of(r["box"])})
    for t in V2_TYPES:
        for r in json.load(open(os.path.join(P.ROOT, "data", "validation", "manifests_v2", f"{t}.json")))["records"]:
            if r["status"] in ("train", "test") and r.get("box"):
                out.append({"id": f"v2:{t}:{r['id']}", "source": f"v2 {t} {r['status']}", "date": r["date"],
                            "box": r["box"], "centre": r.get("centre") or centre_of(r["box"])})
    return out


def centre_of(b):
    return [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]


def cluster_and_split(ty, rows):
    """Rule 5 clusters over the qualifying v3 events and every v1/v2 event; rule 6 exclusions; the §3/§4 split."""
    good = [r for r in rows if r["qa"] == "pass"]
    seen = seen_records()
    cs = S2.clusters(good + seen)             # any two events within 7 days and 500 km, whatever their source
    mine = []
    for c in cs:
        v3 = [r for r in c if not r["id"].startswith(("v1:", "v2:"))]
        if not v3:
            continue
        old = [r["id"] for r in c if r["id"].startswith(("v1:", "v2:"))]
        k = "+".join(r["id"] for r in v3)
        for r in v3:
            r["cluster"] = k
        if old:
            for r in v3:
                r.update(status="excluded", reason=f"the same event (7 days, 500 km) as an event used in v1/v2: {old[0]}"
                         + (f" (+{len(old) - 1})" if len(old) > 1 else ""))
            continue
        near = [s["id"] for r in v3 for s in seen if G.bbox_gap_km(r["box"], s["box"]) < P.TEST_GAP_KM]
        if near:
            for r in v3:
                r.update(status="excluded", reason=f"a box is within 1 km of a v1/v2 training or test box: {near[0]}")
            continue
        mine.append(k)
    ids = sorted(mine)
    order = [ids[i] for i in np.random.default_rng(P.SEED).permutation(len(ids))]
    by = {k: [r for r in good if r.get("cluster") == k] for k in ids}
    out = {"seed": P.SEED, "n_qualifying_clusters": len(ids), "draw_order": order}
    if ty == "compound":
        test = order[:P.CAP_M9]
        for k in order:
            for r in by[k]:
                r["status"] = "test" if k in test else "not drawn"
        out.update(test_clusters=test, train_clusters=[])
        if all(r["candidate_is_elevation"] for k in test for r in by[k]) and test:
            out["shortcut"] = "every component of every test event ships plain elevation: M9 is scored as elevation only"
    else:
        n = len(ids)
        if n >= P.ICE_TRAIN_MIN_CLUSTERS:
            h = (n + 1) // 2
            test, train = order[:h], order[h:]
        else:
            test, train = (order, []) if n >= P.MIN_EVENTS else ([], [])
        for k in order:
            for r in by[k]:
                r["status"] = "test" if k in test else "train" if k in train else "excluded"
                if r["status"] == "excluded":
                    r["reason"] = "fewer than 2 qualifying ice-jam events"
        out.update(test_clusters=test, train_clusters=train,
                   method="learned" if n >= P.ICE_TRAIN_MIN_CLUSTERS else "fixed")
    if len(out["test_clusters"]) < P.MIN_EVENTS:
        out["stop"] = ("fewer than 2 qualifying ice-jam events" if ty == "ice_jam" else
                       f"{len(out['test_clusters'])} qualifying compound event cluster"
                       f"{'s' if len(out['test_clusters']) != 1 else ''}, 2 are needed")
    return out


def build(ty):
    units = json.load(open(registry.OUT))["units"]
    cands = compound_candidates() if ty == "compound" else ice_candidates()
    rows = []
    for e in cands:
        rows.append(qa(ty, e, units))
        print(rows[-1]["id"], rows[-1]["qa"], rows[-1]["reason"], flush=True)
    split = cluster_and_split(ty, rows)
    m = {"type": ty, "plan_name": P.NAMES[ty], "protocol": "FLOOD_V3_PLAN.md", "n_candidates": len(rows),
         "join_days": P.JOIN_DAYS, "join_km": P.JOIN_KM, "registry": "data/validation/manifests/registry.json",
         **split, "n_test_events": sum(r["status"] == "test" for r in rows),
         "n_train_events": sum(r["status"] == "train" for r in rows), "records": rows}
    os.makedirs(P.MANIFESTS, exist_ok=True)
    json.dump(m, open(os.path.join(P.MANIFESTS, f"{ty}.json"), "w"), indent=1, sort_keys=True)
    print("==", ty, len(rows), "candidates,", split["n_qualifying_clusters"], "qualifying clusters, test",
          split["test_clusters"], split.get("stop") or "", flush=True)


if __name__ == "__main__":
    a = sys.argv[1]
    if a == "harvest":
        want = {e["id"] for t in ("compound", "ice_jam")
                for e in (compound_candidates() if t == "compound" else ice_candidates())
                if e["source"] == "GFD v1" and prefilter(t, e) is None}
        print(sorted(want), flush=True)
        harvest(want)
    else:
        guard.single_job()
        guard.ee_init()
        build(a)
