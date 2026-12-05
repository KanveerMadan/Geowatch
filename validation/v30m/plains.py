"""
§3 source 5: waterlogging events from GeoWatch's existing Sentinel-1 v3 labeller on the plains route (round 3, R29,
experiments/flood_round3/plains.py and labels_r3.py on exp/flood-round3), for plain-years no earlier round used.

Round 3's own code is called unchanged; its caches and result files are never written (the screen's cache is pointed
at the 30 m cache, and the screen's result is written here, not to round 3's results/plains_candidates.json).

- Events: one (plain, year), round 3's definition. CHOICE: the years are those with Sentinel-1 data (2015 on) that
  round 3 did not use (its DEV years 2016-2021 and reserve years 2022-2025): 2015 and 2026.
- Candidate squares: round 3's screen rules unchanged (driver check, flat squares, ranked by IMERG 3-day total at the
  peak, 20 km from burned units, Sentinel-1 timing and baselines, the first 6).
- Label: round 3's v3 Sentinel-1 label (observability, s1_label, s1_states) on the whole 20 km search square at 30 m
  (the event's mapped area), in [peak - 1 d, peak + 14 d] (round 3's waterlogging lag). CHOICE: round 3 then placed an
  8 km box on the flood (round 4's place()); the plan forbids flood-centred boxes, so the square itself is the AOI
  and is tiled like every other source (§2).

    python -m validation.v30m.plains screen
    python -m validation.v30m.plains label
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import sys

import numpy as np

from validation.v30m import protocol as P

R3 = os.path.expanduser("~/gw-floodproto")
R3_PLAINS_CACHE = os.path.expanduser("~/.cache/geowatch/flood_round3/plains")
CACHE = os.path.join(P.CACHE, "plains")
YEARS = (2015, 2026)
OUT = os.path.join(P.CACHE, "plains_candidates.json")


def _r3():
    if R3 not in sys.path:
        sys.path.insert(0, R3)
    for m in [m for m in sys.modules if m == "experiments" or m.startswith("experiments.")]:
        if not getattr(sys.modules[m], "__file__", "") or R3 not in (sys.modules[m].__file__ or ""):
            del sys.modules[m]
    from experiments.flood_round3 import plains as PL
    from experiments.flood_round3 import select_r3 as S
    os.makedirs(CACHE, exist_ok=True)
    for f in os.listdir(R3_PLAINS_CACHE):                 # relief per plain: read-only copies (metadata)
        if f.startswith("relief_") and not os.path.exists(os.path.join(CACHE, f)):
            shutil.copy(os.path.join(R3_PLAINS_CACHE, f), os.path.join(CACHE, f))
    PL.CACHE = CACHE
    return PL, S


def screen():
    """Round 3's screen() for YEARS, writing OUT (its body, with the output path and years changed)."""
    from validation import guard
    PL, S = _r3()
    ee = PL._ee()
    pts = S._used_points()
    res = json.load(open(OUT)) if os.path.exists(OUT) else {"candidates": [], "refused": [], "events": []}
    seen = {(e["plain"], e["year"]) for e in res["events"]}
    for plain in PL.PLAINS:
        relief = PL.flat_squares(ee, plain)
        L = PL.lattice(plain)
        for year in YEARS:
            if (plain, year) in seen:
                continue
            guard.wait(f"{plain} {year}")
            (a, b) = PL.PLAINS[plain][1]
            last = dt.date.fromisoformat(f"{year}-{b}") + dt.timedelta(days=PL.MAX_LAG + 1)
            ev = {"plain": plain, "year": year, "split": "30m"}
            if last > dt.date.today():
                ev["refused"] = (f"the wet season ({a} to {b}) plus the 14-day Sentinel-1 window is not over "
                                 f"(ends {last.isoformat()})")
                res["events"].append(ev)
                json.dump(res, open(OUT, "w"), indent=1)
                continue
            peak, rain3 = PL.event_peak(ee, plain, year)
            ev |= {"peak_day": peak, "rain_3day_mm": rain3}
            if rain3 < 20:
                ev["refused"] = "driver check failed (plain IMERG 3-day < 20 mm)"
                res["events"].append(ev)
                continue
            sr = PL.square_rain(ee, plain, year, peak)
            order = sorted((k for k in relief if relief[k] < PL.FLAT_SD_M), key=lambda k: (-sr.get(k, 0.0), k))
            taken = 0
            pk = dt.date.fromisoformat(peak)
            for k in order:
                if taken >= PL.SQUARES_PER_EVENT:
                    break
                w, s_, e, n = L[k]
                lon, lat = (w + e) / 2, (s_ + n) / 2
                unit = f"wl30_{plain}_{year}_{k.split('_', 1)[1]}"
                if any(S._hav((lon, lat), q[:2]) <= 20.0 for q in pts):
                    res["refused"].append({"unit": unit, "why": "within 20 km of a burned unit"})
                    continue
                win = S.s1_passes(ee, lon, lat, (pk - dt.timedelta(days=1)).isoformat(),
                                  (pk + dt.timedelta(days=PL.MAX_LAG + 1)).isoformat())
                if not win:
                    res["refused"].append({"unit": unit, "why": "no Sentinel-1 pass in [peak - 1 d, peak + 14 d]"})
                    continue
                t0, orbit = win[0]
                t0d = dt.date.fromisoformat(t0)
                nb, yr = 0, 0
                for yr in (0, 1):
                    b0 = (t0d - dt.timedelta(days=60 + 365 * yr)).isoformat()
                    b1 = (t0d - dt.timedelta(days=5 + 365 * yr)).isoformat()
                    nb = sum(1 for _, o in S.s1_passes(ee, lon, lat, b0, b1) if o == orbit)
                    if nb >= 2:
                        break
                if nb < 2:
                    res["refused"].append({"unit": unit, "why": "fewer than 2 same-orbit baseline passes"})
                    continue
                res["candidates"].append({
                    "unit": unit, "plain": plain, "year": year, "tags": ["waterlogging"], "event": peak,
                    "peak_day": peak, "rain_3day_mm_plain": rain3, "rain_3day_mm_square": sr.get(k),
                    "relief_sd_m": relief[k], "image": t0, "orbit": orbit, "lag_days": (t0d - pk).days,
                    "baseline_passes": nb, "baseline_year_before": yr == 1, "search_point": [lat, lon],
                    "square": [round(x, 6) for x in L[k]], "cluster": f"pl_{plain}_{year}",
                    "source": "R29 plains screen (IMERG, GLO-30 relief, S1 metadata); v3 Sentinel-1 label"})
                taken += 1
                print(unit, peak, sr.get(k), relief[k], t0, flush=True)
            ev["taken"] = taken
            res["events"].append(ev)
            json.dump(res, open(OUT, "w"), indent=1)
    json.dump(res, open(OUT, "w"), indent=1)
    print(len(res["candidates"]), "candidate squares;", [(e["plain"], e["year"], e.get("taken"), e.get("refused"))
                                                         for e in res["events"]], flush=True)


def label_square(row, ee):
    """The v3 Sentinel-1 label of a whole 20 km square: (y3 states, grid)."""
    _r3()
    from experiments.flood_round3 import labels_r3 as L
    from experiments.flood_round3.relabel_burned import MAX_LAG_DAYS
    from susceptibility.hydro_rasters import utm_grid
    pk = dt.date.fromisoformat(row["peak_day"])
    w, s, e, n = row["square"]
    t, shape, crs = utm_grid((w, s, e, n), P.CELL_M)
    t0, t1 = (pk - dt.timedelta(days=1)).isoformat(), (pk + dt.timedelta(days=MAX_LAG_DAYS["waterlogging"])).isoformat()
    obs = L.observability(ee, t, shape, crs)
    lab = L.s1_label(ee, [w, s, e, n], t0, t1, t, shape, crs)
    y = L.s1_states(lab, obs)
    return y, {"crs": crs, "transform": list(t)[:6], "shape": list(shape)}, {
        "window": [t0, t1], "passes": lab["passes"], "baselines": lab["baselines"]}, L


def tile_label(y, g, aoi, L):
    """Label-only candidate boxes of one square, aligned to its grid's south-west corner (the same rule as
    labels.tile_aoi; observed = FLOODED or DRY; permanent water = the label's PERMANENT state)."""
    n = P.BOX_CELLS
    H, W = y.shape
    a, _, x0, _, e, y1 = g["transform"]
    out = []
    for j in range(H // n):
        for i in range(W // n):
            r1 = H - j * n
            blk = y[r1 - n:r1, i * n:(i + 1) * n]
            fld = blk == L.FLOODED
            obs = (blk == L.FLOODED) | (blk == L.DRY) | (blk == L.PERMANENT)
            pml = blk == L.PERMANENT
            nf, nd = int(fld.sum()), int((obs & ~fld & ~pml).sum())
            if nf < P.MIN_FLOODED or nd < P.MIN_DRY or obs.mean() < P.MIN_OBSERVED_LAND:
                continue
            tx0, ty1 = x0 + i * n * a, y1 + (r1 - n) * e
            meta = {"aoi": aoi, "i": i, "j": j, "crs": g["crs"], "transform": [a, 0.0, tx0, 0.0, e, ty1],
                    "shape": [n, n], "label_flooded": nf, "label_observed_dry": nd, "label_observed": float(obs.mean())}
            out.append((meta, fld, obs, pml))
    return out


def label():
    """Every candidate square, labelled and tiled; one event file per (plain, year) (labels.save's format)."""
    from validation import guard
    from validation.v30m import labels as LB
    PL, S = _r3()
    ee = PL._ee()
    res = json.load(open(OUT))
    by = {}
    for c in res["candidates"]:
        by.setdefault((c["plain"], c["year"]), []).append(c)
    log_p = os.path.join(P.CACHE, "labels_log.json")
    for (plain, year), cs in sorted(by.items()):
        eid = f"s1v3_{plain}_{year}"
        log = json.load(open(log_p)) if os.path.exists(log_p) else {}
        if eid in log and (log[eid].get("ok") or log[eid].get("tries", 0) >= 2):
            continue
        guard.wait(eid)
        try:
            boxes, info = [], {"aois": [], "crs": None}
            for k, c in enumerate(sorted(cs, key=lambda c: c["unit"])):
                y, g, lab, L = label_square(c, ee)
                bs = tile_label(y, g, k + 1, L)
                boxes += bs
                info["aois"].append({"aoi": k + 1, "aoi_name": c["unit"], "product": "Sentinel-1 v3 label",
                                     "layout": "S1v3", "sources": [lab | {"square": c["square"]}], "why": None,
                                     "flooded_cells": int((y == L.FLOODED).sum()), "dry_cells": int((y == L.DRY).sum())})
                print(eid, c["unit"], len(bs), "label boxes", flush=True)
            info["n_label_boxes"] = len(boxes)
            info["dropped_overlap"] = 0
            LB.save(eid, info, boxes)
            log[eid] = {"ok": True, "boxes": len(boxes), "why": None}
        except Exception as ex:          # noqa: BLE001
            log[eid] = {"ok": False, "error": f"{type(ex).__name__}: {str(ex)[:200]}",
                        "tries": log.get(eid, {}).get("tries", 0) + 1}
        log2 = json.load(open(log_p)) if os.path.exists(log_p) else {}
        log2[eid] = log[eid]
        json.dump(log2, open(log_p + ".tmp", "w"), indent=1, sort_keys=True)
        os.replace(log_p + ".tmp", log_p)
        print(eid, log[eid], flush=True)


def events():
    """Candidate rows (events.py's form) for the plain-years with at least one candidate square."""
    res = json.load(open(OUT)) if os.path.exists(OUT) else {"candidates": [], "events": []}
    PL, _ = _r3()
    out = []
    for ev in res["events"]:
        eid = f"s1v3_{ev['plain']}_{ev['year']}"
        (w, s, e, n), _ = PL.PLAINS[ev["plain"]]
        row = {"id": eid, "source": "Sentinel-1 v3 labeller", "name": f"{ev['plain']} {ev['year']} wet season",
               "date": [ev.get("peak_day")] * 2 if ev.get("peak_day") else None, "date_source": "plain IMERG peak",
               "centre": [(w + e) / 2, (s + n) / 2], "event_type": "waterlogging (plains route)",
               "event_type_source": "round 3 plains route", "groups": [], "rain_text": [], "ice_text": [],
               "type": "waterlogging", "type_reason": None, "url": None, "reasons": []}
        if ev.get("refused"):
            row["reasons"].append(ev["refused"])
        elif not ev.get("taken"):
            row["reasons"].append("no candidate square passed the route's rules")
        out.append(row)
    return out


if __name__ == "__main__":
    from validation import guard
    guard.single_job()
    {"screen": screen, "label": label}[sys.argv[1]]()
