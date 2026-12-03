"""
M6 and M7 events: fixed inputs, the 30 m domain, the reference raster and the corridor samples (§4 M6, M7).

    python -m validation.scenario samples     # OSM settlements inside the footprints -> manifest inputs
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request

import numpy as np

from validation import grid as G
from validation import protocol as P
from validation.footprints import OUT as FOOT

CELL = 30.0
CLOSE_CELLS = 2

# Every number below is published; none is fitted. `outlet` is lon, lat.
EVENTS = {
    "thame_2024": {
        "type": "debris_flow_glof", "name": "Thame (Nepal)", "date": "2024-08-16", "outlet": [86.5735, 27.828],
        "outlet_source": "upper Ngole lake, read on the graticule of Khadka et al. 2026 (NHESS 26, 4131), Fig. 1c; "
                         "the upper lake released first and the path runs through the lower lake",
        "lake_areas_m2": [110000.0, 48000.0],
        "volume_rule": "not in GLOF v4.2 -> area-volume scaling (Huggel et al. 2002, V = 0.104 A^1.42) of the two "
                       "lakes that drained, pre-outburst areas 0.11 and 0.048 km2 (Khadka et al. 2026)"},
    "gya_2014": {
        "type": "debris_flow_glof", "name": "Gya (Ladakh)", "date": "2014-08-06", "outlet": [77.6130, 33.6170],
        "outlet_source": "Gya lake, GLOF v4.2 record (sheet RGI60_13_CentralAsia)", "volume_m3": 530000.0,
        "volume_rule": "GLOF v4.2 Mean_Flood_Volume_V0 = 0.53 million m3 (record of 2014-08-06)"},
    "sardoba_2020": {
        "type": "embankment_dam_breach", "name": "Sardoba (Uzbekistan)", "date": "2020-05-01",
        "outlet": [68.421, 40.337], "outlet_source": "breach point published by Petley, AGU Landslide Blog, 4 May 2020 "
                                                      "(western wall)",
        "volume_m3": 922e6, "volume_rule": "not in GDW v1.0; published reservoir volume 922 million m3 (Tavus et al. 2021)",
        "height_m": 29.0, "height_source": "published dam height 29 m (Geneva Water Hub, September 2020)"},
    "brumadinho_2019": {
        "type": "embankment_dam_breach", "name": "Brumadinho (Brazil)", "date": "2019-01-25", "outlet": None,
        "outlet_source": "lowest FABDEM cell of the published reservoir polygon (Zenodo 3872788, Tailings_Reservoir)",
        "outlet_polygon": "brumadinho_reservoir",
        "volume_m3": 12e6, "volume_rule": "B1 is not in GDW v1.0; published storage volume about 12 million m3 "
                                          "(Lumbroso et al. 2021)",
        "height_m": 86.0, "height_source": "published dam height 86 m (Lumbroso et al. 2021)"},
}
EXCLUDED = {
    "debris_flow_glof": [
        ("south_lhonak_2023", "South Lhonak (Sikkim)", "2023-10-03", "no public reference footprint: the mapped extent is "
         "in a restricted archive; the open paper prints a flow-path line only"),
        ("gongbatongsha_2016", "Gongbatongsha (Tibet/Nepal)", "2016-07-05", "no public observed footprint: the open paper "
         "maps modelled flow only")],
    "embankment_dam_breach": [
        ("derna_2023", "Derna (Libya)", "2023-09-11", "registry: round 3 development unit (box overlaps derna)"),
        ("xe_pian_2018", "Xe-Pian Xe-Namnoy (Laos)", "2018-07-23", "registry: M6-M8 v1 development unit")],
}


def footprint(ev):
    return json.load(open(os.path.join(FOOT, f"{ev}.geojson")))


def geometry_sha(ev):
    return hashlib.sha256(json.dumps(footprint(ev)["geometry"], sort_keys=True).encode()).hexdigest()


def domain(ev):
    """30 m UTM grid. The published mapping extent where one is given (its rectangle), else the bounding box of the
    footprint and the outlet with a 1 km margin. A published extent that misses the outlet is grown to hold it."""
    from pyproj import Transformer
    from shapely.geometry import Point, shape
    from shapely.ops import transform, unary_union
    f = footprint(ev)
    g = shape(f["geometry"])
    ext = f["properties"].get("mapping_extent")
    parts = [shape(ext) if ext else g]
    o = outlet_hint(ev)
    c = g.centroid
    crs = G.utm_crs(c.x, c.y)
    tr = Transformer.from_crs(4326, crs, always_xy=True).transform
    b = unary_union([transform(tr, p) for p in parts]).bounds
    m = 0.0 if ext else 1000.0
    box = [b[0] - m, b[1] - m, b[2] + m, b[3] + m]
    ox = transform(tr, Point(*o))
    box = [min(box[0], ox.x - 1000), min(box[1], ox.y - 1000), max(box[2], ox.x + 1000), max(box[3], ox.y + 1000)]
    x0, y1 = np.floor(box[0] / CELL) * CELL, np.ceil(box[3] / CELL) * CELL
    W, H = int(np.ceil((box[2] - x0) / CELL)), int(np.ceil((y1 - box[1]) / CELL))
    return {"crs": crs, "transform": [CELL, 0.0, float(x0), 0.0, -CELL, float(y1)], "shape": [H, W]}


def outlet_hint(ev):
    e = EVENTS[ev]
    if e["outlet"]:
        return e["outlet"]
    from shapely.geometry import shape
    p = shape(json.load(open(os.path.join(FOOT, f"{e['outlet_polygon']}.geojson")))["geometry"]).centroid
    return [p.x, p.y]


def _rasterize(geoms_lonlat, g, all_touched):
    from affine import Affine
    from pyproj import Transformer
    from rasterio.features import rasterize
    from shapely.ops import transform
    tr = Transformer.from_crs(4326, g["crs"], always_xy=True).transform
    return rasterize([(transform(tr, x), 1) for x in geoms_lonlat], out_shape=tuple(g["shape"]),
                     transform=Affine(*g["transform"]), fill=0, all_touched=all_touched, dtype="uint8") > 0


def reference(ev, g):
    """Cells the published footprint touches (the outburst valleys are 1-3 cells wide)."""
    from shapely.geometry import shape
    return _rasterize([shape(footprint(ev)["geometry"])], g, True)


def to_cell(g, lon, lat):
    from pyproj import Transformer
    x, y = Transformer.from_crs(4326, g["crs"], always_xy=True).transform(lon, lat)
    t = g["transform"]
    return int(np.floor((y - t[5]) / t[4])), int(np.floor((x - t[2]) / t[0]))


def outlet_cell(ev, g, elev):
    e = EVENTS[ev]
    if e["outlet"]:
        return to_cell(g, *e["outlet"])
    from shapely.geometry import shape
    m = _rasterize([shape(json.load(open(os.path.join(FOOT, f"{e['outlet_polygon']}.geojson")))["geometry"])], g, False)
    z = np.where(m & np.isfinite(elev), elev, np.inf)
    return tuple(int(v) for v in np.unravel_index(np.argmin(z), z.shape))


def thin(mask):
    """Zhang-Suen skeleton."""
    a = np.pad(np.asarray(mask, np.uint8), 1)
    while True:
        changed = 0
        for step in (0, 1):
            p2, p4, p6, p8 = np.roll(a, 1, 0), np.roll(a, -1, 1), np.roll(a, -1, 0), np.roll(a, 1, 1)
            p3, p5 = np.roll(p2, -1, 1), np.roll(p6, -1, 1)
            p7, p9 = np.roll(p6, 1, 1), np.roll(p2, 1, 1)
            ring = [p2, p3, p4, p5, p6, p7, p8, p9]
            n = sum(r.astype(int) for r in ring)
            t = sum(((ring[k] == 0) & (ring[(k + 1) % 8] == 1)).astype(int) for k in range(8))
            c = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0) if step == 0 else (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
            kill = (a == 1) & (n >= 2) & (n <= 6) & (t == 1) & c
            changed += int(kill.sum())
            a[kill] = 0
        if not changed:
            return a[1:-1, 1:-1] > 0


def samples(ref):
    """Centreline samples: skeleton of the reference (gaps of a few cells closed) taken in row order; a cell is
    kept when it is at least 250 m from every kept one."""
    from scipy import ndimage as nd
    s3 = np.ones((3, 3), bool)
    closed = nd.binary_closing(np.pad(ref, 3), s3, iterations=CLOSE_CELLS)[3:-3, 3:-3] | ref
    cells = [tuple(int(v) for v in p) for p in np.argwhere(thin(closed))]
    keep = []
    for p in cells:
        if all((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 >= (P.SAMPLE_M / CELL) ** 2 for q in keep):
            keep.append(p)
    return keep


OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter")      # public servers of the same OSM data


def fetch_settlements(ev):
    """OSM place=* nodes inside the footprint; raises when the look-up fails (a failed look-up is never 'none')."""
    from shapely.geometry import Point, shape
    f = footprint(ev)
    g = shape(f["geometry"])
    w, s, e, n = g.bounds
    q = f'[out:json][timeout:90];node["place"]({s},{w},{n},{e});out body;'
    d, errs = None, []
    for url in OVERPASS:
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(),
                                         headers={"User-Agent": "research-client"})
            d = json.load(urllib.request.urlopen(req, timeout=120))
            if "remark" in d:
                raise RuntimeError(d["remark"])
            break
        except Exception as ex:          # noqa: BLE001
            d = None
            errs.append(f"{url.split('/')[2]}: {type(ex).__name__} {str(ex)[:60]}")
    if d is None:
        raise RuntimeError("; ".join(errs))
    nodes = [x for x in d["elements"] if x["type"] == "node"]
    return {"base": d["osm3s"]["timestamp_osm_base"], "in_bbox": len(nodes),
            "places": [{"id": x["id"], "lon": x["lon"], "lat": x["lat"], "place": x["tags"]["place"]}
                       for x in nodes if g.contains(Point(x["lon"], x["lat"]))]}


def build_samples():
    out = {ev: fetch_settlements(ev) for ev in EVENTS}
    p = os.path.join(FOOT, "settlements.json")
    json.dump({"source": "OpenStreetMap place=* nodes (ODbL 1.0), Overpass API", "events": out}, open(p, "w"), indent=1)
    for k, v in out.items():
        print(k, v["base"], v["in_bbox"], "in box,", len(v["places"]), "inside the footprint")


if __name__ == "__main__":
    {"samples": build_samples}[sys.argv[1]]()
