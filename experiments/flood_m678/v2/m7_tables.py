"""
M6–M8 v2 step 3-4 for M7 on DEV: terrain, a first M7 physics, and the comparison with elevation and HAND.
Method fixed in decisions.md (2026-11-29) before any M7 table or score existed.

    cd ~/gw-r3pin-r35 && PYTHONPATH=.:$HOME/gw-m678v2/experiments/flood_m678 python -B ~/gw-m678v2/experiments/flood_m678/v2/m7_tables.py

Units: usable M7 DEV labels (>= 50 flooded and >= 50 dry). Domain: the 8 km box plus a 2 km margin, terrain as in
dev_tables (GLO-30 elevation and slope, MERIT HAND and upstream area).
- levee_breach: river stage from per-reach GEOGloWS discharge on the breach day (the corridor's per-reach forcing),
  spread by connected routing. No levee crest data is used: none is verified for these sites, so this physics is
  river-stage spreading with the barrier left open. Ablation: the seasonal median discharge instead of the event.
- reservoir_breach: the stored volume V (m7_strata storage) is released from the channel cell nearest the dam
  (within 1 km, else the dam cell). The level W* <= z_source + H (H = dam height, 10 m when unknown) at which the
  connected stored volume equals V is found (routing.volume_limited); score = W* - minimax spill elevation.
  Ablation: no volume limit (level z_source + H).
Scores: elev (-z), hand (-HAND), phys, the ablation; AUC on the box's labelled cells.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import sys

import numpy as np

V2 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(V2))
OUT = os.path.join(V2, "m7_dev_comparison.json")
SRC = os.path.expanduser("~/.cache/geowatch/m678v2/sources")
H_DEFAULT_M = 10.0


def _load(n):
    spec = importlib.util.spec_from_file_location(f"v2{n}", os.path.join(V2, f"{n}.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


S, R, DT, C, B = _load("storage"), _load("routing"), _load("dev_tables"), _load("corridor"), _load("ee_batch")


def dam_height_m(lid):
    src, row = lid.split(":", 1)
    try:
        if src == "asdso":
            for r in csv.DictReader(open(os.path.join(SRC, "asdso", "asdso_incidents.csv"), encoding="utf-8-sig", errors="replace")):
                if (r.get("Incident ID") or "").strip() == row:
                    return float(r["Dam Height"].replace(",", "")) * 0.3048 or None
        if src == "npdp":
            for r in csv.DictReader(open(os.path.join(SRC, "npdp", "npdp_failures_1984.csv"))):
                if r["event_id"] == row:
                    return float(r["dam_height_m"].replace(",", "")) or None
    except (ValueError, KeyError):
        return None
    return None


def auc(s, y):
    from experiments.flood_validation.harness import auc as A
    k = np.isfinite(s) & np.isin(y, (0, 1))
    if (y[k] == 1).sum() < 50 or (y[k] == 0).sum() < 50:
        return None
    a = A(s[k], (y[k] == 1).astype(int), (y[k] == 0).astype(int))
    return None if a is None else round(float(a), 4)


def main():
    import labels_m678 as LM
    from experiments.flood_validation import references as Rf
    from experiments.flood_validation.harness_round4 import window_in
    from pyproj import Transformer
    from susceptibility.hydro_rasters import utm_grid
    S.init()
    B.wait_for_round3()                     # before the first Earth Engine call too
    ee = LM.init_ee()
    B.install(ee, os.environ.get("GEE_PROJECT_ID"))
    leads = {r["lead_id"]: r for r in csv.DictReader(open(os.path.join(V2, "leads.csv")))}
    strata = json.load(open(os.path.join(V2, "m7_strata_2.3.json")))["components"]
    qa = {r["lead"]: r for r in json.load(open(os.path.join(V2, "label_qa.json")))["labels"]}
    stor = {l["lead_id"]: l["storage_m3"] for c in strata.values() for l in c["leads"]}
    done = json.load(open(OUT)) if os.path.exists(OUT) else {}
    for p in csv.DictReader(open(os.path.join(V2, "provenance.csv"))):
        lid = p["lead"]
        if p["type"] != "M7" or p["usable"] != "True" or lid in done:
            continue
        B.wait_for_round3()
        z0 = np.load(S.dev_path("labels", lid.replace(":", "__") + ".npz"), allow_pickle=False)
        m = json.loads(str(z0["meta"]))
        lat, lon = m["centre"]
        dom = Rf.square_bbox(lat, lon, 8000.0 + 2 * DT.MARGIN_M)
        t, shape, crs, T = DT.terrain(ee, dom)
        bt, bshape, _ = utm_grid(tuple(m["bbox"]))
        r0, c0 = window_in(t, shape, bt, bshape)
        sl = (slice(r0, r0 + bshape[0]), slice(c0, c0 + bshape[1]))
        y = z0["y"]
        z = T["z"]
        res = {"submode": p["submode"], "stratum": strata.get(p["component"], {}).get("stratum"),
               "m7_evidence": qa.get(lid, {}).get("m7_evidence", True), "flooded": int((y == 1).sum()), "dry": int((y == 0).sum())}
        sc = {"elev": -z[sl], "hand": -T["hand"][sl]}
        if p["submode"] == "levee_breach":
            pts, pv = C.reach_forcing(T, dom, m["date"][:10])
            if pts is None:
                res["phys"] = "no GEOGloWS reach with discharge in the domain"
            else:
                for name, v in (("phys", pv[0]), ("phys_seasonal", pv[1])):
                    sc[name] = C.phys_q(T, C.per_cell(T, t, crs, pts, v))[sl]
                res["q_event_median"], res["q_seasonal_median"] = float(np.median(pv[0])), float(np.median(pv[1]))
        else:
            L = leads[lid]
            x, yy = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(float(L["lon"]), float(L["lat"]))
            rr, cc = int((yy - t.f) / t.e), int((x - t.c) / t.a)
            ch = np.nan_to_num(T["upa"]) >= DT.UPA_CHANNEL
            cr, ccs = np.nonzero(ch)
            if len(cr):
                d = np.hypot(cr - rr, ccs - cc) * 30.0
                k = int(np.argmin(d))
                if d[k] <= 1000:
                    rr, cc = int(cr[k]), int(ccs[k])
            H = dam_height_m(lid) or H_DEFAULT_M
            V = stor.get(lid)
            src = (np.array([rr]), np.array([cc]))
            lvmax = float(z[rr, cc]) + H
            res.update(dam_height_m=H, storage_m3=V, source_cell=[rr, cc])
            sc["phys_nolimit"] = R.physics_score(z, [src], [lvmax])[sl]
            if V:
                wstar, _ = R.volume_limited(z, src, lvmax, float(V), 900.0)
                sc["phys"] = R.physics_score(z, [src], [wstar])[sl]
                res["level_above_source_m"] = round(wstar - float(z[rr, cc]), 2)
            else:
                res["phys"] = "storage unknown: no volume-limited release"
        res["auc"] = {k: auc(v, y) for k, v in sc.items()}
        done[lid] = res
        json.dump(done, open(OUT, "w"), indent=1, sort_keys=True)
        print(lid, json.dumps(res), flush=True)


if __name__ == "__main__":
    main()
