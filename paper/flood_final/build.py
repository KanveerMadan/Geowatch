"""
Proof pack (FLOOD_FINAL_PLAN.md step 5): for every validated type its manifest, record, methods, data licences and one
figure per event (reference, method, elevation baseline), in paper/flood_final/<type>/.

    python -m paper.flood_final.build [type ...]

It reads the locked labels and inputs from the cache and scores nothing new: each event's AUC / IoU is recomputed only to
check that the figure shows what the record says, and the build stops if one differs.
"""
from __future__ import annotations

import importlib
import json
import os
import shutil
import sys

import numpy as np

from analysis import flood_records as R
from analysis.flood_results import ROWS
from validation import chips, guard
from validation import evaluate as E
from validation import protocol as P

OUT = os.path.dirname(os.path.abspath(__file__))
SOURCES = {
    "GFD v1": "Global Flood Database v1 (Tellman et al. 2021, Nature), MODIS, 250 m, CC BY-NC 4.0",
    "Copernicus EMS": "Copernicus EMS Rapid Mapping public vector products, free with attribution",
    "round-3 Sentinel-1 v3": "GeoWatch Sentinel-1 label v3 (contains modified Copernicus Sentinel data)",
}
INPUTS = {
    "fluvial": ["FABDEM v1-2 (CC BY-NC-SA 4.0)", "MERIT Hydro v1.0.1 (CC BY-NC 4.0)"],
    "pluvial": ["FABDEM v1-2 (CC BY-NC-SA 4.0)", "MERIT Hydro v1.0.1 (CC BY-NC 4.0)", "IMERG V07 (NASA open data)",
                "Dynamic World (CC BY 4.0)", "JRC Global Surface Water 1.4 (free, attribution)"],
    "flash_flood": ["FABDEM v1-2 (CC BY-NC-SA 4.0)", "MERIT Hydro v1.0.1 (CC BY-NC 4.0)", "IMERG V07 (NASA open data)",
                    "HydroSHEDS 15\" (free, attribution)", "JRC Global Surface Water 1.4 (free, attribution)"],
    "snowmelt": ["FABDEM v1-2 (CC BY-NC-SA 4.0)", "MERIT Hydro v1.0.1 (CC BY-NC 4.0)",
                 "ERA5-Land (Copernicus products licence)", "HydroSHEDS 15\" (free, attribution)"],
    "coastal": ["FABDEM v1-2 (CC BY-NC-SA 4.0)", "MERIT Hydro v1.0.1 (CC BY-NC 4.0)",
                "GTSM v3, ERA5 reanalysis, Copernicus CDS (Copernicus products licence)"],
    "waterlogging": ["Copernicus DEM GLO-30 (free, attribution)", "HydroSHEDS 15\" (free, attribution)",
                     "JRC Global Surface Water 1.4 and Monthly History (free, attribution)", "GHSL (CC BY 4.0)",
                     "Sentinel-1 and Sentinel-2 (Copernicus, free)", "ESA WorldCover (CC BY 4.0)", "SoilGrids (CC BY 4.0)",
                     "CHIRPS (CC BY 4.0)", "IMERG V07 (NASA open data)", "ERA5-Land (Copernicus products licence)",
                     "sat-io shoreline (licence to confirm, see LICENCES.md)", "OpenStreetMap (ODbL 1.0)"],
    "debris_flow_glof": ["FABDEM v1-2 (CC BY-NC-SA 4.0)", "GLOF database v4.2, Zenodo 23370149 (CC BY 4.0)",
                         "OpenStreetMap place nodes (ODbL 1.0)"],
}
CAND = {"fluvial": "s = -(z(HAND) + z(elevation)) / 2, z-scored within the box",
        "pluvial": "s = z(sink depth) + z(log upstream area) + z(IMERG 72 h event rain)",
        "flash_flood": "s = z(log upstream area) - z(HAND) + z(IMERG maximum 3 h intensity over the upstream catchment)",
        "snowmelt": "s = -z(HAND) + z(ERA5-Land snow-water-equivalent loss upstream in the 14 days before the event)",
        "coastal": "cells below the event water level (GTSM, event maximum at the nearest point) that connect to the sea "
                   "score water level - elevation; every other cell scores below every connected cell",
        "waterlogging": "the frozen round-3 model anc_elev_lgbm_wl (lambda 1.0)",
        "debris_flow_glof": "LAHARZ section A = 0.05 V^(2/3) on the steepest-descent path from the lake outlet (FABDEM, 30 m)"}


def _pct(s):
    from scipy.stats import rankdata
    out = np.full(s.shape, np.nan)
    ok = np.isfinite(s)
    out[ok] = rankdata(s[ok]) / max(1, ok.sum())
    return out


def panels(path, title, items):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    fig, ax = plt.subplots(1, len(items), figsize=(3.1 * len(items), 3.5))
    for a, (name, img, kind) in zip(ax, items):
        if kind == "ref":       # 0 not scored, 1 dry, 2 flooded
            a.imshow(img, cmap=ListedColormap(["#e6e6e6", "#d8c79c", "#1f5fa8"]), vmin=0, vmax=2, interpolation="nearest")
        elif kind == "corridor":
            a.imshow(img, cmap=ListedColormap(["#e6e6e6", "#1f5fa8", "#c0392b", "#6b3fa0"]), vmin=0, vmax=3,
                     interpolation="nearest")
        else:
            a.set_facecolor("#e6e6e6")
            a.imshow(img, cmap="viridis", vmin=0, vmax=1, interpolation="nearest")
        a.set_title(name, fontsize=8)
        a.set_xticks([])
        a.set_yticks([])
    fig.suptitle(title, fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, .95))
    fig.savefig(path, dpi=75, metadata={"Software": None}, pil_kwargs={"optimize": True})
    plt.close(fig)


def _ref(f, d):
    return np.where(f, 2, np.where(d, 1, 0))


def classification(ty, man, rec, d):
    ev = {e["event"]: e for e in rec["events"]}
    for name, recs in sorted(E._used(man).items()):
        boxes, show = [], []
        for r in recs:
            if ty == "waterlogging":
                from validation import m3
                from validation.methods import waterlogging as W
                t = m3.table(r["id"])
                sh = tuple(t["grid"]["shape"])
                s = W.candidate(t, W.load())
                b = W.baseline({"elevation_m": t["X"][:, t["F"].index("elev_glo30")]})
                f, dry = t["y"] == 1, t["y"] == 0
            else:
                m = importlib.import_module(f"validation.methods.{ty}")
                e = {"id": r["id"], "source": r["source"], "began": r["date"][0], "ended": r["date"][1]}
                lab, _ = chips.label(e)
                c = chips.chip(ty, e, lab)
                if lab["sha256"] != r["label_sha256"] or chips.chip_sha(c) != r["chip_sha256"]:
                    raise SystemExit(f"{r['id']}: label or inputs differ from the manifest")
                ok, _ = chips.usable(ty, c, lab, m)
                s, b = (np.where(ok, g(c), np.nan) for g in (m.candidate, m.baseline))
                f, dry, sh = lab["flooded"], lab["dry"], lab["flooded"].shape
            boxes.append((s, b, f, dry))
            show.append((r["id"], s.reshape(sh), b.reshape(sh), _ref(f, dry).reshape(sh)))
        a = E.event_auc(boxes)
        for k in ("candidate_auc", "baseline_auc"):
            if abs(a[k] - ev[name][k]) > 1e-9:
                raise SystemExit(f"{ty} {name}: {k} {a[k]} differs from the record {ev[name][k]}")
        for i, s, b, ref in show:
            panels(os.path.join(d, "figures", f"{i}.png"),
                   f"{i}   {recs[0]['date'][0]}   event AUC: method {a['candidate_auc']:.3f}, baseline {a['baseline_auc']:.3f}",
                   [("reference: flooded (blue), dry (tan)", ref, "ref"), ("method (percentile)", _pct(s), "score"),
                    ("baseline: -elevation (percentile)", _pct(b), "score")])


def scenario(ty, man, rec, d):
    from validation import scenario as S
    ev = {e["event"]: e for e in rec["events"]}
    for name, recs in sorted(E._used(man).items()):
        r = recs[0]
        ref = S.reference(name, r["grid"])
        el, path, pred, _ = E.corridor_of(ty, r)
        pts = S.samples(ref) + [S.to_cell(r["grid"], q["lon"], q["lat"]) for q in r["settlements"]]
        iou, cap = E.overlap(pred, ref, pts)
        if abs(iou - ev[name]["iou"]) > 1e-9 or abs(cap - ev[name]["capture"]) > 1e-9:
            raise SystemExit(f"{ty} {name}: differs from the record")
        hs = _pct(el)
        panels(os.path.join(d, "figures", f"{name}.png"), f"{name}   IoU {iou:.3f}   captured {cap:.0%}",
               [("elevation (percentile)", hs, "score"),
                ("reference only (blue), corridor only (red), both (purple)",
                 ref.astype(int) + 2 * pred.astype(int), "corridor")])


def methods(ty, name, man, rec):
    used = [r for r in man["records"] if r["status"] == "used"]
    src = sorted({r["source"] for r in used})
    why = {}
    for r in man["records"]:
        if r["status"] == "excluded":
            k = (r["reason"] or "").split(" of round")[0].split(" of m678")[0].split(" of rounds")[0]
            k = "box less than 30% built-up" if "built-up, below" in k else k.split(" unit round3:")[0]
            why[k] = why.get(k, 0) + 1
    L = [f"# {rec['plan_name']} {name}", "", f"**Outcome: `{rec['outcome']}`.** {rec['reason']}.", "", "## Evidence", "",
         f"- Reference: {'; '.join(SOURCES.get(s, s) for s in src)}.",
         f"- {man['n_candidates']} candidate records; {man['n_qualifying_events']} qualifying events; {rec['n_events']} used "
         f"(cap {man['cap']}, seeded shuffle with seed {man['seed']}).",
         f"- Locked at `{rec['lock_tag']}` ({rec['lock_commit'][:12]}), before any score; scored once at {rec['commit'][:12]}."]
    if "same_source_near_pairs_left_separate" in man:
        L.append(f"- {man['same_source_near_pairs_left_separate']} pairs of same-source records lie within 7 days and 500 km of "
                 "each other. The plan joins only different sources, so they count as separate events.")
    if rec.get("statement"):
        L.append(f"- {rec['statement']}")
    L += ["- Excluded, with the number of records:"] + [f"  - {k}: {n}" for k, n in sorted(why.items(), key=lambda t: -t[1])]
    L += ["", "## Method", "", f"- Method: {CAND[ty]}."]
    if ty in P.SCENARIO:
        L += ["- No baseline. Pass: mean IoU of at least 0.30 and at least 70 % of the corridor samples (every 250 m along the "
              "reference's centreline, plus OpenStreetMap settlements inside it) captured in each event.",
              "- This validates a scenario screen only: no forecast or depth."]
        if ty == "debris_flow_glof":
            L += ["- Dropped for want of a public observed footprint: South Lhonak 2023, Gongbatongsha 2016.",
                  "- Thame's lake volume is area-volume scaling (Huggel et al. 2002); Gya's is GLOF v4.2's published value.",
                  "- Corridor cells not connected to the path (8-neighbour): 255 of 2,156 in Gya, 116 of 1,704 in Thame. None "
                  "flooded. This was found after scoring and the method was not changed."]
    else:
        L += ["- Baseline: minus elevation.",
              "- Score per event: rank AUC of flooded against dry cells, over the event's pooled boxes, on cells where both the "
              "method and the baseline have every input. Permanent water and ocean are left out. Pass: mean AUC of at least "
              "0.70 over at least 2 events with at least 50 flooded and 50 dry cells each. The higher mean ships.",
              "- What ships: " + ("plain elevation" if rec["outcome"] == "validated_baseline" else "the method") + "."]
    L += ["", "## Results", ""]
    if ty in P.SCENARIO:
        L += ["| event | IoU | samples captured | samples |", "|---|---|---|---|"]
        L += [f"| {e['event']} | {e['iou']:.3f} | {e['capture']:.0%} | {e['samples']} |" for e in rec["events"]]
        L.append(f"| **mean** | **{rec['means']['iou']:.3f}** | | |")
    else:
        L += ["| event | flooded cells | dry cells | method AUC | baseline AUC |", "|---|---|---|---|---|"]
        L += [f"| {e['event']} | {e['flooded']} | {e['dry']} | {e['candidate_auc']:.3f} | {e['baseline_auc']:.3f} |"
              for e in rec["events"]]
        L.append(f"| **mean** | | | **{rec['means']['candidate']:.3f}** | **{rec['means']['baseline']:.3f}** |")
        sc = np.array([e["candidate_auc"] for e in rec["events"]]), np.array([e["baseline_auc"] for e in rec["events"]])
        L += ["", f"Spread over events (not a pass criterion): method {sc[0].min():.3f} to {sc[0].max():.3f}, baseline "
              f"{sc[1].min():.3f} to {sc[1].max():.3f}; the method is ahead in {(sc[0] > sc[1]).sum()} of {len(sc[0])} events."]
    L += ["", "One figure per box in `figures/`. Grey is not scored.", "", "## Limits", "",
          "- The result holds for ranking cells inside boxes around past mapped floods. It isn't a probability, a depth, a "
          "forecast, or evidence that any place is safe."]
    if "GFD v1" in src:
        L.append("- MODIS maps miss floods under cloud or trees, short floods and narrow ones, at 250 m.")
    lic = ["# Data licences", "", "| source | role |", "|---|---|"]
    lic += [f"| {SOURCES.get(s, s)} | reference |" for s in src]
    if ty in P.SCENARIO:
        lic[-len(src):] = [f"| {r['source']}: {r['licence']}, {r['url']} | reference ({r['id']}) |" for r in used]
    lic += [f"| {s} | input |" for s in INPUTS[ty]]
    lic += ["", "Non-commercial research use only: several sources are CC BY-NC or CC BY-NC-SA. Earth Engine is used under its "
            "non-commercial terms."]
    return "\n".join(L) + "\n", "\n".join(lic) + "\n"


def build(ty):
    rec = R.load(ty)
    if rec is None or rec["outcome"] not in (R.VALIDATED, R.BASELINE):
        return False
    name = {n: t for _, n, t, _ in ROWS}[ty]
    mp = os.path.join(P.MANIFESTS, f"{ty}.json")
    if E.sha(mp) != rec["manifest_sha256"]:
        raise SystemExit(f"{ty}: the manifest differs from the record")
    man = json.load(open(mp))
    d = os.path.join(OUT, ty)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, "figures"))
    shutil.copy(mp, os.path.join(d, "manifest.json"))
    shutil.copy(os.path.join(R.RESULTS_DIR, f"{ty}.json"), os.path.join(d, "record.json"))
    (scenario if ty in P.SCENARIO else classification)(ty, man, rec, d)
    m, lic = methods(ty, name, man, rec)
    open(os.path.join(d, "METHODS.md"), "w").write(m)
    open(os.path.join(d, "LICENCES.md"), "w").write(lic)
    print(ty, len(os.listdir(os.path.join(d, "figures"))), "figures; every event matches the record", flush=True)
    return True


if __name__ == "__main__":
    guard.single_job()
    E.check()
    for t in sys.argv[1:] or [n for _, n, _, _ in ROWS]:
        build(t)
