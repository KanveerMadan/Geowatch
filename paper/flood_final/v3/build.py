"""
Flood v3 proof pack (FLOOD_V3_PLAN.md §6 step 8): for each scored test flood, the v3 method vs plain elevation vs the
real flood (M8 ice jam; M9 and M7 stopped before a test, so they have their records only); the records and methods.

    python -m paper.flood_final.v3.build
"""
from __future__ import annotations

import json
import os
import shutil

import numpy as np

from paper.flood_final.build import _pct, _ref, panels
from validation import chips
from validation import protocol as P1
from validation.evaluate import auc
from validation.v3 import evaluate as E
from validation.v3 import methods as V
from validation.v3 import protocol as P

OUT = os.path.dirname(os.path.abspath(__file__))


def ice_maps(rec, man):
    by = {r["id"]: r for r in man["records"]}
    d = os.path.join(OUT, "ice_jam", "figures")
    os.makedirs(d, exist_ok=True)
    for e in rec["events"]:
        r = by[e["event"]]
        ev = {"id": r["id"], "source": r["source"], "began": r["date"][0], "ended": r["date"][1]}
        lab, _ = chips.label(ev)
        c = chips.chip("fluvial", ev, lab)
        elev = np.asarray(c["elevation_m"], np.float64)
        ok = np.asarray(c["land"], bool) & np.isfinite(elev)
        jam = np.load(os.path.join(E.JAM_DIR, f"{r['id']}.npy"))
        if E.sha(os.path.join(E.JAM_DIR, f"{r['id']}.npy")) != e["jam_sha256"]:
            raise SystemExit(f"{r['id']}: jam-site score differs from the record")
        ok &= np.isfinite(jam)
        s = np.where(ok, V.ice_candidate(np.where(ok, elev, np.nan), np.where(ok, jam, np.nan)), np.nan)
        b = np.where(ok, -elev, np.nan)
        f, dr = lab["flooded"] & ok, lab["dry"] & ok
        for k, v in (("method_auc", s), ("elevation_auc", b)):
            if abs(auc(v[f], v[dr]) - e[k]) > 1e-12:
                raise SystemExit(f"{r['id']}: {k} differs from the record")
        panels(os.path.join(d, f"{r['id']}.png"),
               f"{r['id']}   {e['date'][0]}   {r['cause']}   AUC: jam-site method {e['method_auc']:.3f}, "
               f"plain elevation {e['elevation_auc']:.3f}",
               [("real flood: flooded (blue), dry (tan)", _ref(f, dr), "ref"),
                ("jam-site method (percentile)", _pct(s), "score"), ("plain elevation (percentile)", _pct(b), "score"),
                ("jam-site score (percentile)", _pct(np.where(ok, jam, np.nan)), "score")])


def build():
    summary = {}
    for ty in P.TYPES:
        rec = json.load(open(os.path.join(P.RESULTS, f"{ty}.json")))
        d = os.path.join(OUT, ty)
        os.makedirs(d, exist_ok=True)
        shutil.copy(os.path.join(P.RESULTS, f"{ty}.json"), os.path.join(d, "record.json"))
        shutil.copy(os.path.join(P.MANIFESTS, f"{ty}.json"), os.path.join(d, "manifest.json"))
        row = {"outcome": rec["outcome"], "reason": rec["reason"], "result_sha256": rec["result_sha256"]}
        if rec["events"]:
            ice_maps(rec, json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json"))))
            row["figures"] = len(rec["events"])
        summary[ty] = row
    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    build()
