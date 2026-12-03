"""
M6 and M7 reference footprints (§3 source 4), from published maps only. Published vectors are used as they
are; two published figures (CC BY 4.0) are vectorised from their pixels and graticule. Nothing is drawn.

    python -m validation.footprints build     # data/validation/footprints/<event>.geojson

Sources live in ~/.cache/geowatch/validation/refs/ with the SHA-256 pinned below.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sys

import numpy as np

from validation import protocol as P

REFS = os.path.join(P.CACHE, "refs")
OUT = os.path.join(P.ROOT, "data", "validation", "footprints")

SOURCES = {
    "brumadinho_2019": {
        "file": "brumadinho/Upload_Brumadinho.zip", "layer": "Observed_FloodExtent_wgs84z23s.shp",
        "url": "https://zenodo.org/records/3872788", "licence": "CC BY 4.0",
        "citation": "Lumbroso et al. 2021, NHESS 21, 21-37 (data: doi 10.5281/zenodo.3872788)",
        "note": "published observed extent; mapping extent = its bounding box with the dam, 1 km margin"},
    "brumadinho_reservoir": {
        "file": "brumadinho/Upload_Brumadinho.zip", "layer": "Tailings_Reservoir_wgs84z23s.shp",
        "url": "https://zenodo.org/records/3872788", "licence": "CC BY 4.0",
        "citation": "Lumbroso et al. 2021, NHESS 21, 21-37 (data: doi 10.5281/zenodo.3872788)"},
    "xe_pian_2018": {
        "file": "xepian/FL20180723LAO_shp.zip", "layer": "FL20180723LAO_shp/ST1_20180725_WaterExtent_SanamxayDistrict.shp",
        "url": "https://unosat-maps.web.cern.ch/unosat-maps/LA/FL20180723LAO/FL20180723LAO_shp.zip",
        "licence": "CC BY-SA (HDX)", "citation": "UNITAR-UNOSAT FL20180723LAO, Sentinel-1, 25 July 2018",
        "extent_layer": "FL20180723LAO_shp/ST1_20180713_25_29_AnalysisExtent_SanamxayDistrict.shp"},
    "derna_2023": {
        "file": "derna/unosat_3671.zip", "layer": "FL20230912LBY_SHP/PHR_20230913_FloodExtent_Derna.shp",
        "url": "https://unosat.org/static/unosat_filesystem/3671/FL20230912LBY_SHP.zip",
        "licence": "CC BY-SA (HDX)", "citation": "UNITAR-UNOSAT FL20230912LBY, Pleiades, 13 September 2023"},
    "thame_2024": {
        "file": "thame/LS20240818SHP.zip", "layer": "LS20240818SHP/Planet_20240817_LandslideExtent_ThameVillage.shp",
        "url": "https://unosat.org/static/unosat_filesystem/3919/LS20240818SHP.zip",
        "licence": "CC BY-SA (HDX)", "citation": "UNITAR-UNOSAT LS20240818NPL, PlanetScope, 17 August 2024",
        "extent_layer": "LS20240818SHP/Planet_20240817_AnalysisExtent_ThameVillage.shp",
        "note": "UNOSAT's 'landslide/mudslide extent' of the 16 August 2024 outburst flow"},
    "gya_2014": {
        "file": "gya/schmidt2020.pdf", "figure": "gya", "url": "https://doi.org/10.1007/s11069-020-04262-8",
        "licence": "CC BY 4.0", "citation": "Schmidt, Nuesser, Baghel & Dame 2020, Natural Hazards 104, Fig. 11",
        "note": "flooded area (vegetation, debris, ice/water classes), vectorised from the figure"},
    "sardoba_2020": {
        "file": "sardoba/isprs.pdf", "figure": "sardoba",
        "url": "https://doi.org/10.5194/isprs-archives-XLIII-B3-2021-291-2021",
        "licence": "CC BY 4.0", "citation": "Tavus, Kocaman & Gokceoglu 2021, ISPRS Archives XLIII-B3, Fig. 10",
        "note": "'Flooded area' class, largest connected region; the 'Flooded vegetation' class is not used: the map "
                "shows it scattered over fields on every side of the reservoir"},
}


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        while b := fh.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def _figure(path, page, xref_index):
    sys.path.insert(0, os.path.join(P.CACHE, "pylib"))
    import pymupdf
    from PIL import Image
    d = pymupdf.open(path)
    x = d.extract_image(d[page].get_images()[xref_index][0])
    return np.asarray(Image.open(io.BytesIO(x["image"])).convert("RGB")).astype(int)


def _polygons(mask, to_lonlat):
    from rasterio.features import shapes
    from shapely.geometry import shape
    from shapely.ops import transform, unary_union
    g = [shape(s) for s, v in shapes(mask.astype(np.uint8), mask=mask) if v == 1]
    return transform(lambda x, y: to_lonlat(np.asarray(x), np.asarray(y)), unary_union(g))


def gya_figure(path):
    """Fig. 11. Graticule ticks read in image pixels (1382 x 847)."""
    from scipy import ndimage as nd
    a = _figure(path, 15, 0)
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    top, bot = 7.0, 840.0
    lon_pts = [(95.8, top, 36), (386.0, top, 38), (675.3, top, 40), (965.5, top, 42), (1255.7, top, 44),
               (116.5, bot, 36), (406.7, bot, 38), (696.9, bot, 40), (987.2, bot, 42)]
    lat_pts = [(5.0, 187.0, 40), (5.0, 533.3, 38), (1378.0, 151.7, 40)]
    fit = lambda pts: np.linalg.lstsq(np.array([[x, y, 1] for x, y, _ in pts]), np.array([m for *_, m in pts]),
                                      rcond=None)[0]
    cl, ca = fit(lon_pts), fit(lat_pts)
    blue = (B > 170) & (R < 100) & (B - R > 110)
    ice = (B > 225) & (R > 130) & (R < 215) & (G > 190) & (B - R > 35)
    dark = (B < 170) & (R < 40)                                # the lakes on the map
    m = (blue | ice) & ~dark
    m[:, 1290:] &= False
    m[640:, 1065:] = False                                     # legend
    lab, _ = nd.label(nd.binary_dilation(m, iterations=6), np.ones((3, 3)))
    keep = np.bincount(lab[blue]).argsort()[::-1]
    keep = [k for k in keep if k != 0][0]
    m &= lab == keep
    to = lambda x, y: (77 + (cl[0] * x + cl[1] * y + cl[2]) / 60, 33 + (ca[0] * x + ca[1] * y + ca[2]) / 60)
    H, W = m.shape
    frame = [to(np.array(x), np.array(y)) for x, y in ((5, 7), (1378, 7), (1378, 840), (5, 840))]
    return _polygons(m, to), [(float(p[0]), float(p[1])) for p in frame]


def sardoba_figure(path):
    """Fig. 10. Parallels 40°40' and 40°24' at y = 71.0 and 477.4, meridian 68°32' at x = 304; the scale bar
    (13 km = 178.3 px) and the parallels agree (72.9 m a pixel)."""
    from scipy import ndimage as nd
    a = _figure(path, 4, 3)
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    m = (R < 90) & (G > 200) & (B > 150) & (G - B > 15)
    lab, n = nd.label(m, np.ones((3, 3)))
    m = lab == (np.bincount(lab.ravel())[1:].argmax() + 1)
    dlat = (40 + 24 / 60 - (40 + 40 / 60)) / (477.4 - 71.0)

    def to(x, y):
        lat = 40 + 40 / 60 + (y - 71.0) * dlat
        return 68 + 32 / 60 + (x - 304.0) * (-dlat) / np.cos(np.radians(40.53)), lat
    frame = [to(np.array(x), np.array(y)) for x, y in ((5, 5), (613, 5), (613, 748), (5, 748))]
    return _polygons(m, to), [(float(p[0]), float(p[1])) for p in frame]


def build():
    import geopandas as gpd
    from shapely.geometry import Polygon, box, mapping
    os.makedirs(OUT, exist_ok=True)
    for ev, s in SOURCES.items():
        path = os.path.join(REFS, s["file"])
        extent = None
        if "figure" in s:
            geom, frame = (gya_figure if s["figure"] == "gya" else sardoba_figure)(path)
            extent = Polygon(frame)
        else:
            geom = gpd.read_file(f"zip://{path}!{s['layer']}").to_crs(4326).geometry.union_all()
            if "extent_layer" in s:
                extent = gpd.read_file(f"zip://{path}!{s['extent_layer']}").to_crs(4326).geometry.union_all()
        if not geom.is_valid:
            geom = geom.buffer(0)
        feat = {"type": "Feature", "geometry": mapping(geom),
                "properties": {k: s.get(k) for k in ("url", "licence", "citation", "note", "layer")}
                | {"event": ev, "source_sha256": sha_file(path),
                   "mapping_extent": mapping(extent) if extent is not None else None}}
        p = os.path.join(OUT, f"{ev}.geojson")
        if ev in ("xe_pian_2018",):                      # large; excluded by the registry rule, kept in the cache
            p = os.path.join(REFS, f"{ev}.geojson")
        json.dump(feat, open(p, "w"))
        print(ev, geom.geom_type, [round(v, 4) for v in geom.bounds], round(os.path.getsize(p) / 1e6, 2), "MB")


if __name__ == "__main__":
    build()
