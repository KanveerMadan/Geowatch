"""
M6–M8 v2 step 2: DEV label QA, part B (Earth Engine; protocol in decisions.md, 2026-11-28).

Run from the pinned round-3 checkout, like labels.py:
    cd ~/gw-r3pin-r35 && PYTHONPATH=.:$HOME/gw-m678v2/experiments/flood_m678 python -B ~/gw-m678v2/experiments/flood_m678/v2/label_qa_b.py

1. Optical-vs-radar kappa per event: every usable DEV label of a type still bidding (M7, M8 ice jam). Snowmelt's bid
   stopped at the corridor rule, so its labels are not re-fetched. The label's own scenes are rebuilt on its own box
   grid, merged per sensor family by the same nearest-to-crest rule, and kappa is taken where both families give
   flooded or dry (>= 50 cells, else "not computable").
2. Blind visual sample: seeded (seed 20261128) random usable labels, 4 per submode (fewer where fewer exist). Each
   gets a PNG with the scene nearest the crest (true colour, or Sentinel-1 VV for radar-only labels) beside the same
   image with the label drawn on it. No prediction, score or terrain is drawn or loaded.
Output: label_qa_b.json and PNGs under ~/.cache/geowatch/m678v2/dev/qa_chips/. Resumable per label.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import random
import sys

import numpy as np

V2 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(V2))
OUT = os.path.join(V2, "label_qa_b.json")
CHIPS = os.path.expanduser("~/.cache/geowatch/m678v2/dev/qa_chips")
LABELS = os.path.expanduser("~/.cache/geowatch/m678v2/dev/labels")
SEED, PER_SUBMODE = 20261128, 4


def _load(name):
    spec = importlib.util.spec_from_file_location(f"v2{name}", os.path.join(V2, f"{name}.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


LB, B = _load("labels"), _load("ee_batch")


def lead_rows():
    out = {}
    for seal in ("2.0", "2.3"):
        for comp, lead in LB.dev_leads(None, seal):
            out.setdefault(lead["lead_id"], (comp, lead))
    return out


def selection(prov):
    use = [p for p in prov if p["usable"] == "True"]
    kap = [p["lead"] for p in use if p["type"] == "M7" or p["submode"] == "ice_jam"]
    rng = random.Random(SEED)
    vis = []
    for sub in sorted({p["submode"] for p in use}):
        pool = sorted(p["lead"] for p in use if p["submode"] == sub)
        vis += rng.sample(pool, min(PER_SUBMODE, len(pool)))
    return kap, vis


def rgb(ee, sc, t, shape, crs):
    import labels_m678 as LM
    import susceptibility.hydro_rasters as HR
    if sc["family"] == "radar":
        im = ee.Image(ee.ImageCollection("COPERNICUS/S1_GRD").filter(
            ee.Filter.stringStartsWith("system:index", sc["scene"][:62])).first()).select("VV").rename("vv")
        a = HR.compute_pixels(im, t, shape, crs, f"qa s1 {sc['scene'][:30]}")["vv"]
        g = np.clip((a + 25) / 25, 0, 1)
        return np.dstack([g, g, g])
    img, fam = LM._optical_scene(ee, {"collection": "landsat-c2-l2" if sc["scene"].startswith("L") else "s2",
                                      "scene": sc["scene"], "utc": sc["utc"]})
    if fam.startswith("S2"):
        im = img.select(["B4", "B3", "B2"]).divide(10000)
    elif fam in ("LC08", "LC09"):
        im = img.select(["SR_B4", "SR_B3", "SR_B2"]).multiply(0.0000275).add(-0.2)
    else:
        im = img.select(["SR_B3", "SR_B2", "SR_B1"]).multiply(0.0000275).add(-0.2)
    a = HR.compute_pixels(im.rename(["r", "g", "b"]), t, shape, crs, f"qa rgb {sc['scene'][:30]}")
    return np.clip(np.dstack([a["r"], a["g"], a["b"]]) / 0.3, 0, 1)


def chip(path, img, y, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ov = img.copy()
    ov[y == 1] = 0.6 * ov[y == 1] + 0.4 * np.array([0.0, 0.3, 1.0])
    ov[y == 0] = 0.8 * ov[y == 0] + 0.2 * np.array([1.0, 0.9, 0.2])
    ov[y == -1] = 0.5 * ov[y == -1] + 0.5 * np.array([0.5, 0.5, 0.5])
    fig, ax = plt.subplots(1, 2, figsize=(10, 5.4))
    for a_, im_, tt in ((ax[0], img, "scene"), (ax[1], ov, "label: blue flooded, yellow dry, grey unobserved")):
        a_.imshow(np.nan_to_num(im_)); a_.set_title(tt, fontsize=8); a_.axis("off")
    fig.suptitle(title, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=90)
    plt.close(fig)


def main():
    import labels_m678 as LM
    import requests
    from affine import Affine
    prov = list(csv.DictReader(open(os.path.join(V2, "provenance.csv"))))
    kap, vis = selection(prov)
    rows = lead_rows()
    done = json.load(open(OUT)) if os.path.exists(OUT) else {"kappa": {}, "visual": {}, "selection": {}}
    done["selection"] = {"kappa": kap, "visual": vis, "seed": SEED}
    B.wait_for_round3()                     # before the first Earth Engine call too
    ee = LM.init_ee()
    B.install(ee, os.environ.get("GEE_PROJECT_ID"))
    os.makedirs(CHIPS, exist_ok=True)
    for lid in dict.fromkeys(kap + vis):
        need_k = lid in kap and lid not in done["kappa"]
        need_v = lid in vis and lid not in done["visual"]
        if not (need_k or need_v):
            continue
        B.wait_for_round3()
        try:
            comp, lead = rows[lid]
            z = np.load(os.path.join(LABELS, lid.replace(":", "__") + ".npz"), allow_pickle=False)
            meta = json.loads(str(z["meta"]))
            g = meta["grid"]
            t, shape, crs = Affine(*g["transform"][:6]), tuple(g["shape"]), g["crs"]
            scenes, lo, hi = LB.scenes_for(lead, float(lead["lat"]), float(lead["lon"]), requests.Session())
            radar = [dict(s, scene_orbit=LM.s1_relative_orbit(s["scene"])) for s in scenes
                     if s["collection"] == "sentinel-1-grd" and s.get("baseline")]
            optical = [s for s in scenes if s["collection"] != "sentinel-1-grd"]
            if need_k:
                a = LB.domain_labels(ee, optical, radar, lo, hi, meta["bbox"], t, shape, crs, keep=True)
                res = {"optical_scenes": sum(f == 1 for f in a["families"]) if a else 0,
                       "radar_scenes": sum(f == 2 for f in a["families"]) if a else 0}
                if a and res["optical_scenes"] and res["radar_scenes"]:
                    def fam_merge(fv):
                        ix = [i for i, f in enumerate(a["families"]) if f == fv]
                        return LB.nearest_merge([a["stacks"][i] for i in ix], [a["offsets"][i] for i in ix],
                                                [fv] * len(ix))[0]
                    k, n = LM.kappa(fam_merge(1), fam_merge(2))
                    res.update(kappa=k, both_observed_cells=n,
                               reproduces_label=bool(np.array_equal(a["state"], z["y"])))
                else:
                    res["kappa"] = "not computable: one sensor family only"
                done["kappa"][lid] = res
                print(lid, "kappa", json.dumps(res), flush=True)
            if need_v:
                sc_meta = meta.get("scenes", [])
                if isinstance(sc_meta, str):
                    import ast
                    sc_meta = ast.literal_eval(sc_meta)
                used = [s for s in sc_meta if isinstance(s, dict) and "utc" in s]
                fl = z["y"] == 1                # draw the sensor that made most of the flooded cells (fixed 2026-12-03)
                fam = "radar" if (z["family"][fl] == 2).mean() > 0.5 else "optical"
                sc = min((s for s in used if s["family"] == fam), key=lambda s: abs(s["offset_h"]))
                img = rgb(ee, sc, t, shape, crs)
                p = os.path.join(CHIPS, lid.replace(":", "__") + ".png")
                chip(p, img, z["y"], f"{lid} ({meta['submode']}, {meta['date']}); scene {sc['scene'][:40]} offset {sc['offset_h']} h")
                done["visual"][lid] = {"png": p.replace(os.path.expanduser("~"), "~"), "scene": sc["scene"], "family": fam, "verdict": None}
                print(lid, "chip", p, flush=True)
        except Exception as e:      # noqa: BLE001
            print(lid, "ERROR", type(e).__name__, str(e)[:200], flush=True)
        json.dump(done, open(OUT, "w"), indent=1, sort_keys=True, default=str)


if __name__ == "__main__":
    main()
