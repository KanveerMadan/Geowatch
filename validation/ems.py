"""
Copernicus EMS Rapid Mapping events (§3 source 2): public products, 2022 onward, no login. One activation is
one event. Per AOI: the first delineation product (lowest monitoring number; a grading product where there is
no delineation) with an observed-event layer. The activation's box is centred on its largest flooded polygon.

    python -m validation.ems harvest
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request

import numpy as np

from validation import grid as G
from validation import guard
from validation import protocol as P

DIR = os.path.join(P.CACHE, "ems")
FLOODED = ("Flooded area", "Flood trace")
H = {"User-Agent": "research-client"}


def activations():
    """2022+ activations with their cause group (event type only) and the M2 text test."""
    out = []
    for a in json.load(open(os.path.join(DIR, "list.json")))["results"]:
        p = os.path.join(DIR, f"{a['code']}.json")
        if a["eventTime"][:4] < P.EMS_FROM or a["category"] not in ("Flood", "Storm") or not os.path.exists(p):
            continue
        r = json.load(open(p))["results"][0]
        etype = f"{r['category']}: {r.get('subCategory') or ''}"
        g, why = P.cause_group(etype)
        text = f"{etype} {r.get('name') or ''} {r.get('reason') or ''}".lower()
        out.append({"id": f"ems_{a['code'].lower()}", "code": a["code"], "source": "Copernicus EMS", "cause": etype,
                    "began": r["eventTime"][:10], "ended": r["eventTime"][:10], "group": g, "group_reason": why,
                    "rain_text": [k for k in P.M2_KEYWORDS if k in text], "name": r.get("name"),
                    "url": f"https://rapidmapping.emergency.copernicus.eu/{a['code']}"})
    return sorted(out, key=lambda e: e["id"])


def _layer(url):
    p = os.path.join(DIR, "layers", os.path.basename(url))
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        for k in range(3):
            try:
                b = urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=180).read()
                json.loads(b)
                break
            except Exception:          # noqa: BLE001
                if k == 2:
                    raise
                time.sleep(5 * (k + 1))
        open(p, "wb").write(b)
        time.sleep(0.5)
    return open(p, "rb").read()


def _products(code):
    r = json.load(open(os.path.join(DIR, f"{code}.json")))["results"][0]
    for a in r["aois"]:
        ps = [(0 if p["type"] == "DEL" else 1, int(p.get("monitoringNumber") or 0), l["json"], p)
              for p in a.get("products", []) if p.get("type") in ("DEL", "GRA")
              for l in p.get("layers", []) if "_observedEventA" in (l.get("name") or "")
              and "previous" not in l["name"] and l.get("json")]
        if ps:
            yield a, min(ps, key=lambda x: x[:2])


def harvest_one(e):
    from pyproj import Transformer
    from rasterio.features import rasterize
    from shapely import wkt
    from shapely.geometry import shape as shp
    from shapely.ops import transform, unary_union
    parts, why, shas = [], None, []
    for a, (_, mon, url, prod) in _products(e["code"]):
        raw = _layer(url)
        polys = [shp(f["geometry"]).buffer(0) for f in json.loads(raw)["features"]
                 if f.get("geometry") and f["properties"].get("notation") in FLOODED]
        if polys:
            parts.append((a["number"], mon, url, unary_union(polys), wkt.loads(prod["extent"]).buffer(0)))
            shas.append(hashlib.sha256(raw).hexdigest())
    if not parts:
        return {"why": "no observed flood polygon in a public DEL or GRA product"}
    best = None
    for i, p in enumerate(parts):
        c = p[3].representative_point()
        tr = Transformer.from_crs(4326, G.utm_crs(c.x, c.y), always_xy=True).transform
        for g in getattr(p[3], "geoms", [p[3]]):
            ar = transform(tr, g).area
            if best is None or ar > best[0]:
                best = (ar, i, g.centroid)
    _, i, c = best
    g = G.box_grid(c.x, c.y, P.EMS_SIDE_M, P.EMS_CELL_M)
    tr = Transformer.from_crs(4326, g["crs"], always_xy=True).transform
    from affine import Affine
    t = Affine(*g["transform"])
    # every AOI of the activation that falls in the box counts (one event, all its labels)
    fl = rasterize([(transform(tr, p[3]), 1) for p in parts], out_shape=g["shape"], transform=t, fill=0, dtype="uint8")
    ao = rasterize([(transform(tr, p[4]), 1) for p in parts], out_shape=g["shape"], transform=t, fill=0, dtype="uint8")
    return {"flooded": fl.astype(np.float32), "clear_perc": ao.astype(np.float32), "grid": g,
            "centre": (c.x, c.y), "aoi": parts[i][0], "monitoring": parts[i][1], "layer_url": parts[i][2],
            "layer_sha256": shas[i]}


def path(e):
    return os.path.join(P.LABELS, f"{e['id']}.npz")


def harvest():
    os.makedirs(P.LABELS, exist_ok=True)
    guard.single_job()
    for e in activations():
        if not (e["group"] == "flash_flood" or e["rain_text"]) or os.path.exists(path(e)):
            continue
        guard.wait(e["id"])
        try:
            r = harvest_one(e)
        except Exception as ex:          # noqa: BLE001
            print("FAILED", e["id"], type(ex).__name__, str(ex)[:120], flush=True)
            continue
        meta = {k: v for k, v in r.items() if k not in ("flooded", "clear_perc")} | {"event": e["id"]}
        arr = {k: r[k] for k in ("flooded", "clear_perc") if k in r}
        if arr:
            arr["perm"] = np.zeros_like(arr["flooded"])       # permanent water is read with the inputs (JRC)
        np.savez_compressed(path(e) + ".tmp.npz", meta=np.array(json.dumps(meta)), **arr)
        os.replace(path(e) + ".tmp.npz", path(e))
        print(e["id"], e["cause"], e["rain_text"], r.get("why") or int(r["flooded"].sum()), flush=True)


if __name__ == "__main__":
    harvest()
