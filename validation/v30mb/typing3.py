"""
Plan §3 step 3: the physical rule, for events still only "Flood" or "Storm" after steps 1 and 2. It reads only where
the mapped flooding is: the flooded cells of the event's label boxes (protocol CHOICE), their distance to Natural
Earth's coastline and to MERIT Hydro channels with upstream area >= 1,000 km2.

- Coastal: >= 25 % of flooded cells within 5 km of the coastline, and the event type is "Storm" (UNOSAT hazard TC or
  ST counts as Storm, CHOICE) or the title or description says cyclone, hurricane, typhoon or storm.
- River: not coastal, and >= 50 % of flooded cells within 2 km of such a channel.
- Otherwise not typed (excluded, reason recorded).

Distances are computed on 90 m tiles of the event's UTM zone (90 km a side, plus the rule's margin).

    python -m validation.v30mb.typing3       -> ~/.cache/geowatch/validation_30m_b/typing3.json
"""
from __future__ import annotations

import json
import os

import numpy as np

from validation.v30mb import labels as L
from validation.v30mb import protocol as P

OUT = os.path.join(P.CACHE, "typing3.json")
TILE_M, PIX_M = 90_000.0, 90.0


def flooded_xy(boxes):
    xs, ys = [], []
    for m, f, _, _ in boxes:
        a, _, x0, _, e, y1 = m["transform"]
        r, c = np.nonzero(f)
        xs.append(x0 + (c + 0.5) * a)
        ys.append(y1 + (r + 0.5) * e)
    return (np.concatenate(xs), np.concatenate(ys)) if xs else (np.zeros(0), np.zeros(0))


def coastline():
    import pyogrio
    return pyogrio.read_dataframe(f"/vsizip/{os.path.join(P.SRC, 'ne', P.NE_COAST)}.zip")


def tile_distances(crs, x, y, coast):
    """(coast distance m, big-channel distance m) of points (x, y) in `crs`, tile by tile."""
    import ee
    from pyproj import Transformer
    from rasterio.features import rasterize
    from affine import Affine
    from scipy import ndimage as nd
    from shapely.geometry import box
    from shapely.ops import transform
    from validation import inputs as I
    dc, dr = np.full(len(x), np.nan), np.full(len(x), np.nan)
    kx, ky = np.floor(x / TILE_M).astype(int), np.floor(y / TILE_M).astype(int)
    to_ll = Transformer.from_crs(crs, 4326, always_xy=True).transform
    to_u = Transformer.from_crs(4326, crs, always_xy=True).transform
    mg = 1000 * max(P.COAST_KM, P.RIVER_KM) + PIX_M
    upa_img = ee.Image(I.P.MERIT).select("upa").gte(P.RIVER_UPA_KM2).unmask(0).rename("c").toFloat()
    for tx, ty in sorted(set(zip(kx, ky))):
        sel = (kx == tx) & (ky == ty)
        x0, y1 = tx * TILE_M - mg, (ty + 1) * TILE_M + mg
        n = int(round((TILE_M + 2 * mg) / PIX_M))
        g = {"crs": crs, "transform": [PIX_M, 0.0, x0, 0.0, -PIX_M, y1], "shape": [n, n]}
        ch = I.pixels(upa_img, g, "merit big channels")["c"]
        ch = np.nan_to_num(ch, nan=0.0) > 0
        tb = transform(to_ll, box(x0, y1 - n * PIX_M, x0 + n * PIX_M, y1))
        cl = coast[coast.intersects(tb.buffer(0.1))]
        lines = [transform(to_u, gm) for gm in cl.geometry]
        co = rasterize([(gm, 1) for gm in lines], out_shape=(n, n), transform=Affine(PIX_M, 0, x0, 0, -PIX_M, y1),
                       fill=0, dtype="uint8", all_touched=True).astype(bool) if lines else np.zeros((n, n), bool)
        r = np.clip(((y1 - y[sel]) / PIX_M).astype(int), 0, n - 1)
        c = np.clip(((x[sel] - x0) / PIX_M).astype(int), 0, n - 1)
        dr[sel] = nd.distance_transform_edt(~ch)[r, c] * PIX_M if ch.any() else np.inf
        dc[sel] = nd.distance_transform_edt(~co)[r, c] * PIX_M if co.any() else np.inf
    return dc, dr


def is_storm(e):
    if (e.get("event_type") or "").lower().startswith("storm") or e.get("hazard_code") in ("TC", "ST"):
        return True
    t = " ".join(str(e.get(k) or "") for k in ("title", "description")).lower()
    return any(w in t for w in P.STORM_WORDS)


def classify(e, coast):
    info, boxes = L.load(e["id"])
    x, y = flooded_xy(boxes)
    if not len(x):
        return {"type": None, "why": "no flooded cell in any label box (step 3 cannot read where the flooding is)"}
    dc, dr = tile_distances(boxes[0][0]["crs"], x, y, coast)
    cs = float(np.mean(dc <= 1000 * P.COAST_KM))
    rs = float(np.mean(dr <= 1000 * P.RIVER_KM))
    storm = is_storm(e)
    r = {"flooded_cells": int(len(x)), "coast_share": cs, "river_share": rs, "storm": storm}
    if cs >= P.COAST_SHARE and storm:
        return r | {"type": "coastal", "why": None}
    if rs >= P.RIVER_SHARE:
        return r | {"type": "fluvial", "why": None}
    why = [f"{rs:.0%} of flooded cells within 2 km of a >= 1,000 km2 channel (50 % needed for river)"]
    if cs >= P.COAST_SHARE:
        why.append(f"{cs:.0%} within 5 km of the coast but not a storm event")
    else:
        why.append(f"{cs:.0%} within 5 km of the coast (25 % and a storm needed for coastal)")
    return r | {"type": None, "why": "step 3: not typed: " + "; ".join(why)}


def run():
    from validation import guard
    cand = json.load(open(os.path.join(P.CACHE, "candidates.json")))
    log = json.load(open(L.LOG))
    out = json.load(open(OUT)) if os.path.exists(OUT) else {}
    coast = coastline()
    for e in cand["events"]:
        if e["reasons"] or e.get("typing_step") != 3 or e["id"] in out:
            continue
        lg = log.get(e["id"])
        if lg is None:
            continue                       # not labelled (training events past the bound)
        if not lg.get("ok") or lg.get("why"):
            out[e["id"]] = {"type": None, "why": "label unavailable: " + (lg.get("why") or lg.get("error") or "")}
        else:
            guard.wait(e["id"])
            try:
                out[e["id"]] = classify(e, coast)
            except Exception as ex:      # noqa: BLE001
                out[e["id"]] = {"type": None, "why": f"step 3 inputs could not be read: {type(ex).__name__}: "
                                                     f"{str(ex)[:160]}"}
        json.dump(out, open(OUT + ".tmp", "w"), indent=1, sort_keys=True)
        os.replace(OUT + ".tmp", OUT)
        print(e["id"], out[e["id"]], flush=True)


if __name__ == "__main__":
    from validation import guard
    from validation.v21 import protocol as P21
    guard.single_job()
    P21.no_battery_pause()
    guard.ee_init()
    run()
