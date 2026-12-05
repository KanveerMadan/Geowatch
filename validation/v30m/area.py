"""
The 30 m trained method on a user's area, exactly as it was tested: the 2 km x 2 km box (67 x 30 m cells) centred
on the area, the same features (validation/v30m/features.py), the same frozen trees and lambda. NumPy, SciPy and
Earth Engine only (the hosted runtime).

The flood's year is not known for a user's area. CHOICE (as v2): the last complete year for built-up, and water
history up to the year before it (capped by the JRC record).
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from validation import grid as G
from validation import inputs as I
from validation.v30m import features as F
from validation.v30m import model as Mod
from validation.v30m import protocol as P


class Missing(RuntimeError):
    """A required input is missing for the area."""


def area_score(ty, bbox, year=None, root=None):
    """(grid, score, scored mask) on the 2 km box at the centre of the area. NaN where an input is missing or the
    cell is permanent water (JRC occurrence >= 80 %)."""
    w, s, e, n = bbox
    g = G.box_grid((w + e) / 2, (s + n) / 2, P.BOX_SIDE_M, P.CELL_M)
    year = year or dt.date.today().year - 1
    f = F.compute(ty, g, year)
    j = I.jrc(g)
    elev = np.asarray(f["elevation_m"], np.float64)
    m = Mod.load(ty, root)
    X = np.stack([np.asarray(f[k], np.float64) for k in m["feats"]], -1)
    ok = np.isfinite(elev) & np.isfinite(j) & (np.nan_to_num(j, nan=100.0) < P.JRC_PERMANENT_PCT) & np.isfinite(X).all(-1)
    if ok.sum() < 2:
        raise Missing("no cell of the box has every input")
    score = np.full(elev.shape, np.nan)
    score[ok] = Mod.score_cells(m, X[ok], elev[ok])
    return g, score, ok
