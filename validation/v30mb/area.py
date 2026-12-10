"""
A part B trained method on a user's area, as it was tested: the 2 km x 2 km box (67 x 30 m cells) centred on the
area, the same features (validation/v30mb/features.py), the same frozen trees and lambda. NumPy, SciPy, pyproj,
shapely and Earth Engine only (the hosted runtime).

A user's area has no flood event. CHOICE (as part A): the last complete year for built-up and water history; for
coastal, the baseline's water level is the GTSM highest level 2005-2024 at the nearest point (the same value the
model's feature uses); for flash, IMERG's highest 3-hour total on record is read for the area's cell.
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from validation import grid as G
from validation import inputs as I
from validation.v30mb import features as F
from validation.v30mb import model as Mod
from validation.v30mb import protocol as P
from validation.v30mb import statics


class Missing(RuntimeError):
    """A required input is missing for the area."""


def area_score(ty, bbox, year=None, root=None, name=None, imerg_point=None):
    """(grid, score, scored mask, baseline score) on the 2 km box at the centre of the area. NaN where an input is
    missing or the cell is permanent water (JRC occurrence >= 80 %). imerg_point: statics.imerg_point or a caller's
    copy of it (the app starts that read early)."""
    w, s, e, n = bbox
    lon, lat = (w + e) / 2, (s + n) / 2
    g = G.box_grid(lon, lat, P.BOX_SIDE_M, P.CELL_M)
    year = year or dt.date.today().year - 1
    level = imerg = None
    if ty == "coastal":
        level, _, _ = statics.gtsm_max(lon, lat)
        if level is None:
            raise Missing("no GTSM sea level near the area")
    if ty == "flash_flood":
        imerg = (imerg_point or statics.imerg_point)(lon, lat)
    f = F.compute(ty, g, {"date": [f"{year}-01-01", f"{year}-01-01"]}, level=level, imerg=imerg)
    j = I.jrc(g)
    bn = -np.asarray(f["sea_score"], np.float64) if ty == "coastal" else np.asarray(f["elevation_m"], np.float64)
    m = Mod.load(name or ty, root)
    flags = {P.POOL_FLAG: 1.0} if ty == "flash_flood" else {}
    X = np.stack([np.full(bn.shape, flags[k]) if k in flags else np.asarray(f[k], np.float64) for k in m["feats"]], -1)
    own = np.stack([np.asarray(f[k], np.float64) for k in P.features(ty)], -1)
    ok = np.isfinite(bn) & np.isfinite(j) & (np.nan_to_num(j, nan=100.0) < P.JRC_PERMANENT_PCT) & np.isfinite(own).all(-1)
    if ok.sum() < 2:
        raise Missing("no cell of the box has every input")
    score = np.full(bn.shape, np.nan)
    score[ok] = Mod.score_cells(m, X[ok], bn[ok])
    return g, score, ok, np.where(ok, -bn, np.nan)
