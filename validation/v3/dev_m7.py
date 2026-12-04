"""
FLOOD_V3_PLAN.md §5 / §6 step 2: M7's development check on the two seen events, Brumadinho (tailings: LAHARZ corridor)
and Sardoba (water: volume-limited spread). Reported only; it decides nothing. Inputs, grids, footprints and samples
are v1's (data/validation/manifests/embankment_dam_breach.json; v1's cached FABDEM chips).

    python -m validation.v3.dev_m7
"""
from __future__ import annotations

import json
import os

import numpy as np

from validation import evaluate as E1
from validation import protocol as P1
from validation import scenario as S
from validation.v3 import methods as V

OUT = os.path.join(P1.ROOT, "validation", "v3", "dev_m7.json")
DAM = {"brumadinho_2019": "tailings", "sardoba_2020": "water"}


def run():
    man = json.load(open(os.path.join(P1.MANIFESTS, "embankment_dam_breach.json")))
    rows = []
    for r in man["records"]:
        if r["id"] not in DAM:
            continue
        g = r["grid"]
        e, path, v1_pred, v = E1.corridor_of("embankment_dam_breach", r)       # v1's elevation, path and corridor
        ref = S.reference(r["id"], g)
        pts = S.samples(ref) + [S.to_cell(g, q["lon"], q["lat"]) for q in r["settlements"]]
        if DAM[r["id"]] == "water":
            pred = V.volume_spread(e, path, v, r["inputs"]["height_m"])
            how = "volume-limited spread"
        else:
            pred = V.tailings_corridor(e, path, v)
            how = "LAHARZ corridor (C = 0.05)"
        iou, cap = E1.overlap(pred, ref, pts)
        iou1, cap1 = E1.overlap(v1_pred, ref, pts)
        rows.append({"event": r["id"], "dam": DAM[r["id"]], "method": how, "volume_m3": v,
                     "volume_note": r["inputs"].get("volume_rule"), "iou": round(iou, 3), "capture": round(cap, 3),
                     "corridor_cells": int(pred.sum()), "reference_cells": int(ref.sum()), "samples": len(pts),
                     "v1_method": {"iou": round(iou1, 3), "capture": round(cap1, 3), "corridor_cells": int(v1_pred.sum())}})
        print(json.dumps(rows[-1]))
    json.dump({"decides_nothing": True, "note": "development check on seen events (FLOOD_V3_PLAN.md §5); the volumes are "
               "v1's recorded inputs", "events": rows}, open(OUT, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    from validation import guard
    guard.single_job()
    guard.wait("v3 M7 development check")
    guard.ee_init()
    run()
