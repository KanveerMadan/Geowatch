"""
The v2 method on a user's area, exactly as it was tested: a 20 km box at 250 m centred on the area (the test's GFD
box), the same features, the same frozen trees and lambda; the area's cells are then ranked. NumPy, SciPy and Earth
Engine only (the hosted runtime).

The flood's year is not known for a user's area. CHOICE: the last complete year (built-up share), and water history
up to the year before it (capped by the JRC record).
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from validation import grid as G
from validation import inputs as I
from validation import protocol as P1
from validation.v2 import features as F
from validation.v2 import model as Mod


class Missing(RuntimeError):
    """A required input is missing for the area."""


def area_score(ty, bbox, year=None, root=None):
    """(grid, score, scored mask) on the 20 km box around the area. NaN where an input is missing or the cell is
    permanent water."""
    w, s, e, n = bbox
    g = G.box_grid((w + e) / 2, (s + n) / 2, P1.GFD_SIDE_M, P1.GFD_CELL_M)
    year = year or dt.date.today().year - 1
    t = I.terrain(g)
    elev = np.asarray(t["elevation_m"], np.float64)
    j = I.jrc(g)
    keep = np.asarray(t["land"], bool) & np.isfinite(elev) & np.isfinite(j) & (np.nan_to_num(j, nan=100.0) < P1.JRC_PERMANENT_PCT)
    f = F.compute_grid(ty, g, year, t["upa_km2"])
    m = Mod.load(ty, root)
    X = np.stack([np.asarray(f[k], np.float64) for k in m["feats"]], -1)
    ok = keep & np.isfinite(X).all(-1)
    if ok.sum() < 2:
        raise Missing("no cell of the box has every input")
    score = np.full(elev.shape, np.nan)
    score[ok] = Mod.score_cells(m, X[ok], elev[ok])
    return g, score, ok
