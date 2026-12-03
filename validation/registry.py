"""
The development registry (§3a.4): every unit earlier rounds trained on, tested on or sealed. Metadata only
(ids and boxes); no label or score is opened. Output: data/validation/manifests/registry.json

    python -m validation.registry
"""
from __future__ import annotations

import csv
import json
import math
import os

import numpy as np

from validation import grid as G
from validation import protocol as P

R3 = os.path.expanduser("~/gw-floodproto/experiments")
V1 = os.path.expanduser("~/gw-m678/experiments/flood_m678")
V2 = os.path.expanduser("~/gw-m678v2/experiments/flood_m678/v2")
BIG = os.path.expanduser("~/.cache/geowatch/flood_round3/big")
OUT = os.path.join(P.MANIFESTS, "registry.json")
POINT_SIDE_M = 8000        # a unit known only by a point: the rounds' 8 km box
V2_SIDE_M = 20000          # M6-M8 v1/v2 search square


def around(lon, lat, side):
    dy = side / 2 / 111320
    dx = dy / max(0.05, math.cos(math.radians(lat)))
    return [lon - dx, lat - dy, lon + dx, lat + dy]


def build():
    u = {}

    def add(i, src, bbox):
        if bbox is not None and all(np.isfinite(bbox)):
            u.setdefault(f"{src}:{i}", {"id": i, "src": src, "bbox": [round(float(b), 5) for b in bbox]})
    for p in ("flood_core/registry/events.json", "flood_final/registry_units.json",
              "flood_round2/registry_units_round2.json"):
        for r in json.load(open(os.path.join(R3, p)))["units"]:
            g = r["geometry"]
            if g["type"] == "boxes":
                for k, b in enumerate(g["boxes"]):
                    add(f"{r['event_id']}#{k}", "rounds1-2", b["bbox"])
            elif g["type"] == "point_approx":
                add(r["event_id"], "rounds1-2", around(*g["point"], POINT_SIDE_M))
    for n, r in json.load(open(os.path.join(R3, "flood_round3/results/burned_catalog.json"))).items():
        add(n, "round3-dev", r.get("bbox"))
    for d in ("refs", "r311_refs", "tables"):                   # round 3 DEV and test units, MMFlood units included
        for f in sorted(os.listdir(os.path.join(BIG, d))):
            if f.endswith(".npz"):
                m = json.loads(str(np.load(os.path.join(BIG, d, f), allow_pickle=False)["meta"]))
                add(f[:-4], "round3", m.get("bbox"))
    for r in json.load(open(os.path.join(R3, "flood_round3/results/reserve_r3.json")))["units"]:
        add(r["unit"], "round3-reserve", r.get("square") or (around(*r["centre"][:2], POINT_SIDE_M) if r.get("centre") else None))
    for f, k in (("dev_m678.json", "dev"), ("reserve_m678.json", "reserve")):
        for t, cs in json.load(open(os.path.join(V1, f)))[k].items():
            for c in cs.values():
                for x in c:
                    if x.get("reach_point"):
                        la, lo = x["reach_point"]
                        add(x["incident"], f"m678v1-{k}", around(lo, la, V2_SIDE_M))
    pos = {}
    for f in ("leads.csv", "clusters.csv"):
        for r in csv.DictReader(open(os.path.join(V2, f))):
            i = r.get("lead_id") or r.get("id")
            if r.get("lat") and r.get("lon"):
                pos.setdefault(i, (float(r["lon"]), float(r["lat"])))
    for s in ("seal_2.0.json", "seal_2.1.json", "seal_2.2.json", "seal_2.3.json"):
        d = json.load(open(os.path.join(V2, s)))
        for k in ("dev", "reserve"):
            for c in d.get(k) or []:
                for x in c.get("leads", []) if isinstance(c, dict) else []:
                    if x.get("lead_id") in pos:
                        add(x["lead_id"], f"m678v2-{k}", around(*pos[x["lead_id"]], V2_SIDE_M))
    out = sorted(u.values(), key=lambda r: (r["src"], r["id"]))
    os.makedirs(P.MANIFESTS, exist_ok=True)
    json.dump({"rule": "a box overlapping or within 1 km of any of these is excluded (§3a.4)", "units": out},
              open(OUT, "w"), indent=0)
    import collections
    print(len(out), collections.Counter(r["src"] for r in out))


def hits(bbox, units=None):
    """Registry ids the box overlaps or comes within 1 km of."""
    units = units or json.load(open(OUT))["units"]
    return [f"{r['src']}:{r['id']}" for r in units if G.bbox_gap_km(bbox, r["bbox"]) <= P.REGISTRY_KM]


if __name__ == "__main__":
    build()
