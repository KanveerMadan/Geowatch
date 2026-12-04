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
        r = R.load(n, root)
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
    L += [f"- [{mid} {name}](results/{n}.json): `result_sha256` `{(R.load(n, root) or {}).get('result_sha256', 'none')}`"
          for mid, n, name, _ in ROWS]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    t = build()
    if "--check" in sys.argv:
        sys.exit(0 if open(OUT, encoding="utf-8").read() == t else 1)
    open(OUT, "w", encoding="utf-8").write(t)
