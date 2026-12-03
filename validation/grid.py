"""Event boxes: square UTM grids centred on a point."""
from __future__ import annotations

import math

import numpy as np


def utm_crs(lon: float, lat: float) -> str:
    z = min(60, int((lon + 180) // 6) + 1)
    return f"EPSG:{(32600 if lat >= 0 else 32700) + z}"


def box_grid(lon: float, lat: float, side_m: float, cell_m: float) -> dict:
    """{crs, transform (6), shape} of a `side_m` square grid centred on the point."""
    from pyproj import Transformer
    crs = utm_crs(lon, lat)
    x, y = Transformer.from_crs(4326, crs, always_xy=True).transform(lon, lat)
    n = int(round(side_m / cell_m))
    x0, y1 = round((x - n * cell_m / 2) / cell_m) * cell_m, round((y + n * cell_m / 2) / cell_m) * cell_m
    return {"crs": crs, "transform": [cell_m, 0.0, x0, 0.0, -cell_m, y1], "shape": [n, n]}


def cell_lonlat(g: dict):
    from pyproj import Transformer
    a, _, x0, _, e, y1 = g["transform"]
    H, W = g["shape"]
    xx, yy = np.meshgrid(x0 + (np.arange(W) + 0.5) * a, y1 + (np.arange(H) + 0.5) * e)
    return Transformer.from_crs(g["crs"], 4326, always_xy=True).transform(xx, yy)


def lonlat_bounds(g: dict) -> list:
    lon, lat = cell_lonlat(g)
    return [float(lon.min()), float(lat.min()), float(lon.max()), float(lat.max())]


def haversine_km(a, b) -> float:
    (lo1, la1), (lo2, la2) = [tuple(map(math.radians, p)) for p in (a, b)]
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def bbox_gap_km(a, b) -> float:
    """Smallest distance between two lon/lat boxes; 0 when they overlap."""
    dx = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0.0, max(a[1], b[1]) - min(a[3], b[3]))
    lat = min(abs(a[1]), abs(a[3]), abs(b[1]), abs(b[3]))
    return math.hypot(dx * 111.32 * math.cos(math.radians(lat)), dy * 111.32)


def largest_patch(ok: np.ndarray):
    """(row, col) centroid and size of the largest 8-connected patch, or None. Ties: the first in row order."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    H, W = ok.shape
    idx = np.flatnonzero(ok)
    if not len(idx):
        return None
    r, c = idx // W, idx % W
    src, dst = [], []
    for dr, dc in ((0, 1), (1, -1), (1, 0), (1, 1)):
        inside = (r + dr < H) & (c + dc >= 0) & (c + dc < W)
        want = (idx + dr * W + dc)[inside]
        pos = np.searchsorted(idx, want)
        hit = (pos < len(idx)) & (idx[np.minimum(pos, len(idx) - 1)] == want)
        src.append(np.flatnonzero(inside)[hit])
        dst.append(pos[hit])
    src, dst = np.concatenate(src), np.concatenate(dst)
    _, lab = connected_components(coo_matrix((np.ones(len(src), np.int8), (src, dst)), shape=(len(idx),) * 2),
                                  directed=False)
    size = np.bincount(lab)
    first = np.full(len(size), len(idx))
    np.minimum.at(first, lab, np.arange(len(idx)))
    best = min(np.flatnonzero(size == size.max()), key=lambda k: first[k])
    m = lab == best
    return float(r[m].mean()), float(c[m].mean()), int(size[best])
