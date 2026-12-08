"""
FLOOD_RESULTS.md, generated from results/*.json. It's the only authority for flood labels.

    python -m analysis.flood_results          # write it
    python -m analysis.flood_results --check  # fail if the file isn't what the records say
"""
from __future__ import annotations

import os
import sys

from analysis import flood_records as R

ROOT = os.path.dirname(R.RESULTS_DIR)
OUT = os.path.join(ROOT, "FLOOD_RESULTS.md")
ROWS = [("M1", "fluvial", "River", "−(z(HAND) + z(elevation)) / 2"),
        ("M2", "pluvial", "Rain / pluvial", "sink depth + log upstream area + 72 h rain"),
        ("M3", "waterlogging", "Waterlogging", "frozen round-3 model"),
        ("M4", "flash_flood", "Flash", "log upstream area − HAND + 3 h upstream rain"),
        ("M5", "coastal", "Coastal", "connected ground below the event sea level"),
        ("M6", "debris_flow_glof", "Glacial lake outburst (scenario)", "LAHARZ corridor"),
        ("M7", "embankment_dam_breach", "Dam / embankment breach (scenario)", "Froehlich + rating-curve corridor"),
        ("M8", "snowmelt", "Snowmelt", "−HAND + 14-day snow-water loss upstream"),
        ("M8", "ice_jam", "Ice jam", "none"),
        ("M9", "compound", "Compound", "none")]
NOTES = {
    "coastal": "The two means differ by {d:.4f}: the surge step adds nothing that could be told apart from plain elevation.",
    "pluvial": "Only 3 events, all in Copernicus EMS boxes at least 30 % built-up. The margin above 0.70 is {m:.3f}.",
    "waterlogging": "Scored on 5 plains (Sindh, Punjab, Bangladesh, South Sudan, Nigeria); the model was trained on other squares "
                    "of the same plains. Three plain-years score below 0.6. The margin above 0.70 is {m:.3f}.",
    "debris_flow_glof": "Two events, the least the plan allows. Thame's volume is area-volume scaling. The corridor includes small patches cut off "
                        "from the path (12 % of Gya's cells, 7 % of Thame's) that the water can't reach; none of them flooded. They are "
                        "part of the scored method, so they stay in the map and the app says so.",
}


def f3(v):
    return "–" if v is None else f"{v:.3f}"


def build(root=None) -> str:
    L = ["# Flood results", "",
         "Generated from `results/*.json` by `python -m analysis.flood_results`. Don't edit it by hand. Every type was scored once, "
         "under `FLOOD_FINAL_PLAN.md`, against the evidence locked at the tag `flood-final-lock`.", "",
         "Bars: mean ROC AUC of at least 0.70 over 2 or more events (M1–M5, M8 snowmelt); mean IoU of at least 0.30 and at "
         "least 70 % of the corridor samples captured in each event (M6, M7).", "",
         "| Type | Outcome | Method's score | Elevation baseline | Events | Ships | Reason |", "|---|---|---|---|---|---|---|"]
    notes = []
    for mid, n, name, meth in ROWS:
        r = R.load(n, root, v2=False)
        if r is None:
            L.append(f"| {mid} {name} | no record | – | – | – | nothing | no signed record |")
            continue
        m = r.get("means") or {}
        s = f"IoU {m['iou']:.3f}" if "iou" in m else f3(m.get("candidate"))
        ships = {"validated": meth, "validated_baseline": "plain elevation"}.get(r["outcome"], "nothing")
        L.append(f"| {mid} {name} | **`{r['outcome']}`** | {s} | {f3(m.get('baseline'))} | {r['n_events']} | {ships} | "
                 f"{r['reason']} |")
        if n in NOTES and m:
            best = max(v for v in m.values())
            notes.append(f"- **{mid} {name}:** " + NOTES[n].format(
                d=abs(m.get("candidate", 0) - m.get("baseline", 0)), m=best - 0.70))
    L += ["", "M10 groundwater and M11 tsunami aren't offered (not measurable; out of scope).", "",
          "## What these results do and don't say", "",
          "- A pass means the ranking separates flooded from dry cells **inside the mapped boxes of past events**. It isn't a "
          "forecast, a probability, a depth, or a statement that any place is safe or suitable for building.",
          "- M1, M2, M4 and M8 ship the same thing, plain elevation (250 m cells for M1, M4 and M8, 30 m for M2), because it "
          "beat the more elaborate method on the same events. On one area their maps are the same or nearly so: they don't "
          "tell the causes apart, or say whether such a flood can happen there.",
          "- M1, M4, M5 and M8 were tested in 20 km boxes of 250 m MODIS maps (Global Flood Database), M2 in 8 km EMS boxes. The "
          "boxes are centred on the largest mapped flood, where low ground is easy to tell from high ground. A small flat "
          "area is harder.",
          "- Same-source events near each other in time and place stay separate (the plan joins only different sources), so "
          "not every event is fully independent: see `same_source_near_pairs_left_separate` in each manifest.",
          *notes, "", "## Records", ""]
    L += [f"- [{mid} {name}](results/{n}.json): `result_sha256` `{(R.load(n, root, v2=False) or {}).get('result_sha256', 'none')}`"
          for mid, n, name, _ in ROWS]
    return "\n".join(L) + "\n" + build_v2(root) + build_v3(root) + build_v21(root) + build_30m(root)


V2_DIR = os.path.join(ROOT, "results_v2")
V2_ROWS = [("M1", "fluvial", "River"), ("M2", "pluvial", "Rain / pluvial"), ("M4", "flash_flood", "Flash"),
           ("M8", "snowmelt", "Snowmelt")]


def build_v2(root=None) -> str:
    """The v2 section (FLOOD_V2_PLAN.md), from results_v2/*.json. Empty until a v2 record exists; the v1 part above it
    is unchanged."""
    d = os.path.join(os.path.dirname(root), "results_v2") if root else V2_DIR
    recs = {n: R.load(n, d, v2=False) for _, n, _ in V2_ROWS}
    if not any(recs.values()):
        return ""
    L = ["", "## v2: a trained correction on elevation (M1, M2, M4, M8)", "",
         "Generated from `results_v2/*.json`. Under `FLOOD_V2_PLAN.md` (approved 4 Dec 2026), each of these four types got one "
         "locked test (tag `flood-v2-lock`) of `z(−elevation) + λ · z(f)`, where `f` is a LightGBM correction trained only on "
         "other floods. It is `validated` only if its mean AUC on floods it never saw is at least 0.70 and strictly above plain "
         "elevation's on the same floods; otherwise the type stays `validated_baseline`. The v1 rows above are unchanged.", "",
         "| Type | v2 outcome | v2 method | Plain elevation | Test events | λ | Gain, 95 % CI (reporting only) | Reason |",
         "|---|---|---|---|---|---|---|---|"]
    for mid, n, name in V2_ROWS:
        r = recs[n]
        if r is None:
            L.append(f"| {mid} {name} | no v2 record | – | – | – | – | – | – |")
            continue
        m = r.get("means") or {}
        g = r.get("gain_bootstrap")
        ci = f"{g['mean_gain']:+.3f} [{g['ci95'][0]:+.3f}, {g['ci95'][1]:+.3f}]" if g else "–"
        lam = "–" if r.get("lambda") is None else f"{r['lambda']:g}"
        L.append(f"| {mid} {name} | **`{r['outcome']}`** | {f3(m.get('method'))} | {f3(m.get('elevation'))} | "
                 f"{r['n_events']} | {lam} | {ci} | {r['reason']} |")
    L += ["", "- Test floods are whole clusters (any two floods within 7 days and 500 km, whatever their source) that "
          "contain none of v1's scored floods and lie at least 1 km from every training box.",
          "- Feature 7 of the plan is Dynamic World built-up share in the flood's year, which exists only from 2015. By the "
          "plan's rule 5, a flood before 2015 has a missing input and is unavailable; this was decided from dates alone "
          "before anything was trained."]
    for mid, n, name in V2_ROWS:
        u = (recs[n] or {}).get("unavailable_events") or {}
        if u:
            L.append(f"- **{mid} {name}:** {len(u)} test flood{'s' if len(u) != 1 else ''} unavailable and not replaced: "
                     + "; ".join(f"{k} ({v.removeprefix('unavailable: ')})" for k, v in sorted(u.items())) + ".")
    passed = [f"{mid} {name}" for mid, n, name in V2_ROWS if (recs[n] or {}).get("outcome") == "validated"]
    if passed:
        L.append(f"- The app ships the v2 method for {', '.join(passed)} and links its v2 record; for "
                 f"{'that type' if len(passed) == 1 else 'those types'} the v1 note above that it ships plain elevation no "
                 "longer describes the app. The other types stay on plain elevation.")
    L += ["", "### v2 records", ""]
    L += [f"- [{mid} {name}](results_v2/{n}.json): `result_sha256` `{(recs[n] or {}).get('result_sha256', 'none')}`"
          for mid, n, name in V2_ROWS]
    return "\n".join(L) + "\n"



V3_DIR = os.path.join(ROOT, "results_v3")
V3_ROWS = [("M9", "compound", "Compound"), ("M8", "ice_jam", "Ice jam"),
           ("M7", "embankment_dam_breach", "Dam / embankment breach (scenario)")]


def build_v3(root=None) -> str:
    """The v3 section (FLOOD_V3_PLAN.md), from results_v3/*.json. Empty until a v3 record exists; the v1 and v2 parts
    above it are unchanged."""
    d = os.path.join(os.path.dirname(root), "results_v3") if root else V3_DIR
    recs = {n: R.load(n, d, v2=False) for _, n, _ in V3_ROWS}
    if not any(recs.values()):
        return ""
    L = ["", "## v3: the three \"unavailable\" types (M9, M8 ice jam, M7)", "",
         "Generated from `results_v3/*.json`. Under `FLOOD_V3_PLAN.md` (approved 4 Dec 2026), each type got one locked test "
         "(tag `flood-v3-lock`) or stopped before it when fewer than 2 independent events qualified. Classification types "
         "need a mean AUC of at least 0.70 over 2 or more event clusters, and the method must be strictly above plain "
         "elevation to be `validated`; the dam-breach scenario needs a mean IoU of at least 0.30 and 70 % of samples captured "
         "in each event. The v1 and v2 rows above are unchanged.", "",
         "| Type | v3 outcome | v3 method | Plain elevation | Events | Reason |", "|---|---|---|---|---|---|"]
    for mid, n, name in V3_ROWS:
        r = recs[n]
        if r is None:
            L.append(f"| {mid} {name} | no v3 record | – | – | – | – |")
            continue
        m = r.get("means") or {}
        L.append(f"| {mid} {name} | **`{r['outcome']}`** | {f3(m.get('method'))} | {f3(m.get('elevation'))} | "
                 f"{r['n_events']} | {r['reason']} |")
    ice = recs.get("ice_jam") or {}
    if ice.get("events"):
        L += ["", "- **M8 Ice jam** per flood (method / plain elevation): " + "; ".join(
            f"{e['event']} {e['date'][0][:4]} {e['method_auc']:.3f} / {e['elevation_auc']:.3f}" for e in ice["events"])
              + ". The method is `z(−elevation) + z(jam-site score)` (largest channel bend or narrowing within 5 km "
                "downstream, within 2 km of the channel)."]
        if ice.get("outcome") == "validated_baseline":
            L.append("- M8 Ice jam ships plain elevation (250 m cells), the same ranking as M8 snowmelt's.")
    if recs.get("compound"):
        L.append("- **M9 Compound:** of 21 Global Flood Database floods with two or more causes, 7 have a dam-breach cause "
                 "(which ships no method), 10 have a river cause before 2015 (the v2 river model's built-up input starts in "
                 "2015), 2 failed v1's QA; the 2 left are one event (Albania and Croatia, March 2018). See "
                 "`data/validation/manifests_v3/compound.json`.")
    dam = recs.get("embankment_dam_breach") or {}
    if dam:
        dc = {e["event"]: e for e in (dam.get("development_check") or {}).get("events", [])}
        L.append("- **M7 Dam breach:** no candidate had both a published footprint from an allowed source with a stated "
                 "licence and a published released volume; what was found for each is in "
                 "`data/validation/manifests_v3/embankment_dam_breach.json`."
                 + (" Development check on the two seen events (decides nothing): " + "; ".join(
                     f"{k} IoU {v['iou']:.3f}, {v['capture']:.0%} captured ({v['method']})" for k, v in sorted(dc.items()))
                    + "." if dc else ""))
    L += ["", "### v3 records", ""]
    L += [f"- [{mid} {name}](results_v3/{n}.json): `result_sha256` `{(recs[n] or {}).get('result_sha256', 'none')}`"
          for mid, n, name in V3_ROWS]
    return "\n".join(L) + "\n"


V21_DIR = os.path.join(ROOT, "results_v21")
V21_ROWS = [("M8", "snowmelt", "Snowmelt")]


def build_v21(root=None) -> str:
    """The v2.1 section (FLOOD_V21_PLAN.md), from results_v21/*.json. Empty until a v2.1 record exists; every section
    above it is unchanged."""
    d = os.path.join(os.path.dirname(root), "results_v21") if root else V21_DIR
    recs = {n: R.load(n, d, v2=False) for _, n, _ in V21_ROWS}
    if not any(recs.values()):
        return ""
    L = ["", "## v2.1: M8 Snowmelt with a GHSL built-up feature", "",
         "Generated from `results_v21/*.json`. Under `FLOOD_V21_PLAN.md` (approved 4 Dec 2026; M8 only by the owner's "
         "amendment), v2's method and rules were run once more with one change: the built-up feature comes from GHSL "
         "(JRC GHS-BUILT-S, the epoch at or just before each flood's year) instead of Dynamic World, which starts in 2015 "
         "and left M8 with no test floods in v2. One locked test (tag `flood-v21-lock`); `validated` only if the mean AUC "
         "on floods the model never saw is at least 0.70 and strictly above plain elevation's on the same floods. The v1, "
         "v2 and v3 sections above are unchanged.", "",
         "| Type | v2.1 outcome | v2.1 method | Plain elevation | Test events | λ | Gain, 95 % CI (reporting only) | Reason |",
         "|---|---|---|---|---|---|---|---|"]
    for mid, n, name in V21_ROWS:
        r = recs[n]
        if r is None:
            L.append(f"| {mid} {name} | no v2.1 record | – | – | – | – | – | – |")
            continue
        m = r.get("means") or {}
        g = r.get("gain_bootstrap")
        ci = f"{g['mean_gain']:+.3f} [{g['ci95'][0]:+.3f}, {g['ci95'][1]:+.3f}]" if g else "–"
        lam = "–" if r.get("lambda") is None else f"{r['lambda']:g}"
        L.append(f"| {mid} {name} | **`{r['outcome']}`** | {f3(m.get('method'))} | {f3(m.get('elevation'))} | "
                 f"{r['n_events']} | {lam} | {ci} | {r['reason']} |")
    for mid, n, name in V21_ROWS:
        r = recs[n] or {}
        ev = r.get("events") or []
        if ev:
            L.append("")
            L.append(f"- **{mid} {name}** per test flood (v2.1 method / plain elevation): "
                     + "; ".join(f"{e['event']} {e['date'][0][:4]} {e['method_auc']:.3f} / {e['elevation_auc']:.3f}"
                                 for e in ev) + ".")
            wins = sum(e["method_auc"] > e["elevation_auc"] for e in ev)
            g = r.get("gain_bootstrap") or {}
            ci = g.get("ci95")
            gains = sorted(((e["method_auc"] - e["elevation_auc"], e["event"]) for e in ev), reverse=True)
            top = gains[:2]
            total = sum(x for x, _ in gains)
            share = (f"; the two largest gains ({', '.join(f'{k} {x:+.3f}' for x, k in top)}) sum to "
                     f"{sum(x for x, _ in top):+.3f} of the total {total:+.3f}") if len(gains) > 2 else ""
            L.append(f"- **{mid} {name}:** the method beats plain elevation on {wins} of {len(ev)} test floods{share}"
                     + (f", and the 95 % interval of the gain ({ci[0]:+.3f} to {ci[1]:+.3f}) "
                        f"{'includes' if ci[0] <= 0 <= ci[1] else 'excludes'} zero (reported only; the bar decides)"
                        if ci else "") + ".")
        u = r.get("unavailable_events") or {}
        if u:
            L.append(f"- **{mid} {name}:** {len(u)} test flood{'s' if len(u) != 1 else ''} unavailable and not replaced: "
                     + "; ".join(f"{k} ({v.removeprefix('unavailable: ')})" for k, v in sorted(u.items())) + ".")
    L += ["- Test floods are whole clusters (7 days and 500 km, whatever their source) with none of v1's scored floods, "
          "at least 1 km from every training box; the split is in `data/validation/manifests_v21/snowmelt.json`."]
    passed = [f"{mid} {name}" for mid, n, name in V21_ROWS if (recs[n] or {}).get("outcome") == "validated"]
    if passed:
        L.append(f"- Under the plan's step 5 the app's tab for {', '.join(passed)} switches to the v2.1 method and links its "
                 "v2.1 record; from then on the v1 and v2 notes above that it ships plain elevation no longer describe the app.")
    L += ["", "### v2.1 records", ""]
    L += [f"- [{mid} {name}](results_v21/{n}.json): `result_sha256` `{(recs[n] or {}).get('result_sha256', 'none')}`"
          for mid, n, name in V21_ROWS]
    return "\n".join(L) + "\n"


V30M_ROWS = [("M1", "fluvial", "River"), ("M3", "waterlogging", "Waterlogging"), ("M5", "coastal", "Coastal"),
             ("M4", "flash_flood", "Flash"), ("M2", "pluvial", "Rain / pluvial"), ("M8", "snowmelt", "Snowmelt"),
             ("M8", "ice_jam", "Ice jam"), ("M9", "compound", "Compound"),
             ("M7", "embankment_dam_breach", "Dam / embankment breach (scenario)")]     # the plan's scoring order


def _app_30m(n, root):
    """What the app shows for a type after FLOOD_30M_PLAN.md §6, from the records (analysis/flood_records.load)."""
    rec = R.load(n, root)
    if rec is None or rec["outcome"] not in (R.VALIDATED, R.BASELINE):
        return "unavailable"
    if R.is_v30m(rec):
        return "the 30 m map and 30 m record"
    return f"250 m only, labelled \"{R.NEIGHBOURHOOD}\", with links to both records"


def build_30m(root=None) -> str:
    """The 30 m app-scale section (FLOOD_30M_PLAN.md), from results_30m/*.json. Empty until a 30 m record exists;
    every section above it is unchanged."""
    import json
    d = R.v30m_dir(root)
    recs = {n: R.load_30m(n, root) for _, n, _ in V30M_ROWS}
    if not any(recs.values()):
        return ""
    man_dir = os.path.join(os.path.dirname(d), "data", "validation", "manifests_30m")

    def man(n):
        try:
            return json.load(open(os.path.join(man_dir, f"{n}.json")))
        except OSError:
            return {}
    L = ["", "## 30 m app-scale: every type on 30 m cells in 2 km × 2 km boxes", "",
         "Generated from `results_30m/*.json`. Under `FLOOD_30M_PLAN.md` (approved 5 Dec 2026; it replaces v2.1 and "
         "v2.2), each type was tested once on what the app shows: 30 m cells in 2 km × 2 km boxes, tiled over each "
         "event's whole mapped area with a seeded draw (not centred on the flood). Locked at the tag `flood-30m-lock`; "
         "results at `flood-30m-results`. Bar: mean AUC of at least 0.70 over at least 2 test events (clusters); "
         "`validated` if the method's mean is strictly above plain elevation's, `validated_baseline` if elevation "
         "reaches 0.70 and the method doesn't beat it, otherwise unavailable at 30 m. An event's score is the mean of its "
         "boxes' AUCs. For the app the 30 m record is the authority (§6). The sections above are unchanged.", "",
         "| Type | 30 m outcome | Method | Plain elevation | Test events scored / drawn | λ | Gain, 95 % CI (reporting only) | "
         "App shows | Reason |", "|---|---|---|---|---|---|---|---|---|"]
    for mid, n, name in V30M_ROWS:
        r = recs[n]
        if r is None:
            L.append(f"| {mid} {name} | no 30 m record | – | – | – | – | – | {_app_30m(n, root)} | – |")
            continue
        m = r.get("means") or {}
        g = r.get("gain_bootstrap")
        ci = f"{g['mean_gain']:+.3f} [{g['ci95'][0]:+.3f}, {g['ci95'][1]:+.3f}]" if g else "–"
        lam = "–" if r.get("lambda") is None else f"{r['lambda']:g}"
        drawn = len(man(n).get("test_clusters") or [])
        L.append(f"| {mid} {name} | **`{r['outcome']}`** | {f3(m.get('method'))} | {f3(m.get('elevation'))} | "
                 f"{r.get('n_events', 0)} / {drawn} | {lam} | {ci} | {_app_30m(n, root)} | {r['reason']} |")
    L.append("")
    for mid, n, name in V30M_ROWS:
        r = recs[n] or {}
        ev = r.get("events") or []
        if ev:
            L.append(f"- **{mid} {name}** per test event (method / plain elevation, boxes): "
                     + "; ".join(f"{e['event']} {e['dates'][0][:4] if e.get('dates') else ''} {e['method_auc']:.3f} / "
                                 f"{e['elevation_auc']:.3f} ({e['boxes']})" for e in ev) + ".")
            wins = sum(e["method_auc"] > e["elevation_auc"] for e in ev)
            ci = (r.get("gain_bootstrap") or {}).get("ci95")
            L.append(f"- **{mid} {name}:** the method beats plain elevation on {wins} of {len(ev)} scored test events"
                     + (f"; the 95 % interval of the gain ({ci[0]:+.3f} to {ci[1]:+.3f}) "
                        f"{'includes' if ci[0] <= 0 <= ci[1] else 'excludes'} zero (reported only; the bar decides)"
                        if ci else "") + ".")
        u = r.get("unavailable_events") or {}
        if u:
            whys = {}
            for b in r.get("boxes") or []:
                if "unavailable" in b:
                    whys.setdefault(b["cluster"], set()).add(b["unavailable"])
            L.append(f"- **{mid} {name}:** {len(u)} test event{'s' if len(u) != 1 else ''} with no scored box, not "
                     "replaced: " + "; ".join(f"{k} ({'; '.join(sorted(whys.get(k, [v.removeprefix('unavailable: ')])))})"
                                               for k, v in sorted(u.items())) + ".")
    L += ["- Types with fewer than 2 qualifying test events are unavailable at 30 m. The public EMS records give a "
          "flood's subtype (riverine, flash, coastal, …) only for activations used in earlier rounds, which this plan "
          "excludes; unused activations say only \"Flood\" or \"Storm\", which v1's type keywords do not match, so "
          "only v1's rain wording rule and v3's ice-jam rule could type new events. Every excluded event and its reason "
          "is in `data/validation/manifests_30m/excluded.json`.",
          "- Cells with a missing input are never scored (the plan's rule 3). The clay layer (SoilGrids) leaves built-up "
          "land blank, which removed most cells of most rain boxes; the frozen waterlogging model's height-above-"
          "drainage inputs were blank on plains boxes with no mapped water within reach, and its Sentinel-1 water "
          "history cannot be computed before late 2014.",
          f"- In the app (§6): a type that passed at 30 m shows the 30 m map; a type that failed at 30 m but passed "
          f"earlier on 250 m cells (v1, v2, v2.1, v3) shows its earlier 250 m ranking only, labelled \"{R.NEIGHBOURHOOD}\", "
          "with links to both records; any other type is unavailable. M2 and M3 were earlier tested on 30 m cells in 8 km "
          "boxes, not on 250 m cells, so they have no 250 m pass to fall back on. M6 Glacial lake keeps its v1 scenario "
          "result."]
    L += ["", "### 30 m records", ""]
    L += [f"- [{mid} {name}](results_30m/{n}.json): `result_sha256` `{(recs[n] or {}).get('result_sha256', 'none')}`"
          for mid, n, name in V30M_ROWS]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    t = build()
    if "--check" in sys.argv:
        sys.exit(0 if open(OUT, encoding="utf-8").read() == t else 1)
    open(OUT, "w", encoding="utf-8").write(t)
