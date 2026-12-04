"""M3 units: round 3's reserve plains squares (labels, tables and waterlogging features already cached)."""
from __future__ import annotations

import hashlib
import json
import os
import sys

import numpy as np

from validation import grid as G

R3 = os.path.expanduser("~/gw-floodproto/experiments/flood_round3")
BIG = os.path.expanduser("~/.cache/geowatch/flood_round3/big")
PBF = os.path.expanduser("~/.cache/geowatch/floodspeed/pbf")
IDX = os.path.expanduser("~/.cache/geowatch/floodspeed/index")
WL = ("wl_jrc_month_prior", "wl_s1_season_prior", "wl_sm_antecedent", "wl_canal_dist_m", "wl_canal_len_250")
PLAIN_PBF = {"sindh": ("PK", "IN"), "punjab": ("PK", "IN"), "bangladesh": ("BD", "IN"), "south_sudan": ("SS",),
             "nigeria": ("NG",)}


def units():
    d = json.load(open(os.path.join(R3, "results", "reserve_r3.json")))
    return [u for u in d["units"] if u["unit"].startswith("r3pl_")]


def trained():
    """Units the frozen model was fitted on (round 3's DEV comparison lists them by type)."""
    d = json.load(open(os.path.join(R3, "results", "dev_cv_r3.json")))["units"]
    return {u if isinstance(u, str) else u["unit"] for us in d.values() for u in us}


def near(grid):
    """(training units, other registry units) whose box the unit's own 8 km box overlaps or comes within 1 km of.
    The reserve squares of this very set are not compared with one another."""
    from validation import registry
    reserve = {u["unit"] for u in units()}
    us = [r for r in json.load(open(registry.OUT))["units"] if r["id"] not in reserve]
    h = registry.hits(G.lonlat_bounds(grid), us)
    t = trained()
    return [x for x in h if x.split(":", 1)[1] in t], [x for x in h if x.split(":", 1)[1] not in t]


def paths(n):
    return os.path.join(BIG, "tables", f"{n}.npz"), os.path.join(BIG, "ev_wl", f"{n}.npz")


def _sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def table(n):
    tp, wp = paths(n)
    z = np.load(tp, allow_pickle=False)
    m = json.loads(str(z["meta"]))
    w = np.load(wp, allow_pickle=False)
    return {"X": z["X"], "y": z["y"], "F": list(m["features"]), "ev": {k: w[k] for k in WL}, "grid": m["grid"],
            "sha256": {"table": _sha(tp), "wl": _sha(wp)},
            "label_sha256": hashlib.sha256(np.ascontiguousarray(z["y"]).tobytes()).hexdigest()}


def plain(n):
    p = n.split("_")[1]
    return "south_sudan" if p == "south" else p


def canals_strict(g, name):
    """Round 3's canal layers with the swallowed look-up failure removed: every extract of the plain whose own bounds
    meet the box must answer, at least one must cover the box, and any error is raised. (dist, len)."""
    import subprocess

    from affine import Affine
    from pyproj import Transformer
    from rasterio.features import rasterize
    from scipy import ndimage as nd
    from shapely.geometry import shape as shp
    from shapely.ops import transform as stransform
    from susceptibility.hydro_rasters import grid_lonlat_bounds
    sys.path.append(os.path.expanduser("~/gw-floodproto"))
    import importlib.util as U
    sp = U.spec_from_file_location("osm_local_r3", os.path.expanduser("~/gw-floodproto/tools/osm_local.py"))
    mod = U.module_from_spec(sp)
    sp.loader.exec_module(mod)
    t = Affine(*g["transform"][:6])
    H, W = g["shape"]
    w, s, e, n = grid_lonlat_bounds(t, (H, W), g["crs"])
    b = (w - .02, s - .02, e + .02, n + .02)
    seen, geoms, covered = set(), [], False
    for k in PLAIN_PBF[name]:
        f = os.path.join(PBF, f"{k}.osm.pbf")
        info = json.loads(subprocess.check_output(["osmium", "fileinfo", "-j", f], text=True))
        bx = info["header"]["boxes"][0]
        if b[2] < bx[0] or b[0] > bx[2] or b[3] < bx[1] or b[1] > bx[3]:
            continue                                        # the extract does not reach this box
        fc = mod.query(b, f, IDX)
        covered |= bx[0] <= w and bx[1] <= s and bx[2] >= e and bx[3] >= n
        for ft in fc["features"]:
            if "drains_canals" in (ft["properties"].get("classes") or []) and ft["id"] not in seen:
                seen.add(ft["id"])
                geoms.append(shp(ft["geometry"]))
    if not covered:
        raise RuntimeError("no extract covers the box")
    if not geoms:
        return np.full(H * W, 5000.0, np.float32), np.zeros(H * W, np.float32), 0
    tr = Transformer.from_crs(4326, g["crs"], always_xy=True).transform
    m = rasterize([(stransform(tr, x), 1) for x in geoms], out_shape=(H, W), transform=t, all_touched=True,
                  fill=0).astype(bool)
    if not m.any():
        return np.full(H * W, 5000.0, np.float32), np.zeros(H * W, np.float32), len(geoms)
    dist = nd.distance_transform_edt(~m) * abs(t.a)
    k = int(250 / abs(t.a))
    yy, xx = np.mgrid[-k:k + 1, -k:k + 1]
    cnt = nd.convolve(m.astype(np.float32), ((xx ** 2 + yy ** 2) <= k * k).astype(np.float32), mode="constant")
    return np.minimum(dist, 5000.0).astype(np.float32).ravel(), cnt.ravel(), len(geoms)
