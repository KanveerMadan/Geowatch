"""
Flood v2.1 proof pack (FLOOD_V21_PLAN.md step 5): for each scored test flood, the v2.1 method vs plain elevation vs the
real flood; the feature importance of each trained correction; the records and methods.

    python -m paper.flood_final.v21.build
"""
from __future__ import annotations

import json
import os
import shutil

import numpy as np

from paper.flood_final.build import _pct, _ref, panels
from validation.evaluate import auc
from validation.v21 import features as F
from validation.v21 import model as Mod
from validation.v21 import protocol as P

OUT = os.path.dirname(os.path.abspath(__file__))


def event_maps(ty, rec, man):
    m = Mod.load(ty)
    by = {r["id"]: r for r in man["records"]}
    d = os.path.join(OUT, ty, "figures")
    os.makedirs(d, exist_ok=True)
    for e in rec["events"]:
        r = by[e["event"]]
        t = F.table(ty, r)
        u = t["use"]
        sh = u.shape
        s, b = np.full(sh, np.nan), np.full(sh, np.nan)
        s[u] = Mod.score_cells(m, t["X"][u], t["elevation_m"][u])
        b[u] = -t["elevation_m"][u]
        y = t["flooded"][u]
        for k, v in (("method_auc", s[u]), ("elevation_auc", b[u])):
            if abs(auc(v[y], v[~y]) - e[k]) > 1e-12:
                raise SystemExit(f"{e['event']}: {k} differs from the record")
        panels(os.path.join(d, f"{e['event']}.png"),
               f"{e['event']}   {e['date'][0]}   AUC: v2.1 method {e['method_auc']:.3f}, plain elevation {e['elevation_auc']:.3f}",
               [("real flood: flooded (blue), dry (tan)", _ref(t["flooded"] & u, t["dry"] & u), "ref"),
                ("v2.1 method (percentile)", _pct(s), "score"), ("plain elevation (percentile)", _pct(b), "score")])


def importance(ty):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    meta = json.load(open(Mod.meta_path(ty)))
    g = meta["importance_gain"]
    tot = sum(g.values()) or 1.0
    names = sorted(g, key=g.get)
    fig, a = plt.subplots(figsize=(5.5, 3.2))
    a.barh(names, [g[n] / tot for n in names], color="#1f5fa8")
    a.set_xlabel("share of total split gain")
    a.set_title(f"{P.NAMES[ty]}: what the correction uses (lambda {meta['lambda']:g})", fontsize=9)
    fig.tight_layout()
    os.makedirs(os.path.join(OUT, ty), exist_ok=True)
    fig.savefig(os.path.join(OUT, ty, "feature_importance.png"), dpi=90, metadata={"Software": None})
    plt.close(fig)
    return {n: round(g[n] / tot, 4) for n in sorted(g, key=g.get, reverse=True)}


def build():
    summary = {}
    for ty in P.TYPES:
        rec = json.load(open(os.path.join(P.RESULTS, f"{ty}.json")))
        man = json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json")))
        d = os.path.join(OUT, ty)
        os.makedirs(d, exist_ok=True)
        shutil.copy(os.path.join(P.RESULTS, f"{ty}.json"), os.path.join(d, "record.json"))
        row = {"outcome": rec["outcome"], "reason": rec["reason"]}
        if os.path.exists(Mod.meta_path(ty)):
            row["importance_share"] = importance(ty)
        if rec["events"]:
            event_maps(ty, rec, man)
            row["figures"] = len(rec["events"])
        summary[ty] = row
    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    build()
