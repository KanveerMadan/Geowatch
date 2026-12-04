"""
The v3 M8 ice-jam method on a user's area, as it is tested: a 20 km box at 250 m centred on the area (the test's GFD
box), FABDEM elevation and the jam-site score from MERIT Hydro, then z(-elevation) + z(jam-site). NumPy, SciPy and
Earth Engine only (the hosted runtime).
"""
from __future__ import annotations

import numpy as np

from validation import grid as G
from validation import inputs as I
from validation import protocol as P1
from validation.v3 import methods as V


class Missing(RuntimeError):
    """A required input is missing for the area."""


def ice_area_score(bbox):
    """(grid, score, scored mask) on the 20 km box around the area. NaN where an input is missing or the cell is
    permanent water."""
    w, s, e, n = bbox
    g = G.box_grid((w + e) / 2, (s + n) / 2, P1.GFD_SIDE_M, P1.GFD_CELL_M)
    t = I.terrain(g)
    elev = np.asarray(t["elevation_m"], np.float64)
    j = I.jrc(g)
    keep = np.asarray(t["land"], bool) & np.isfinite(elev) & np.isfinite(j) & (np.nan_to_num(j, nan=100.0) < P1.JRC_PERMANENT_PCT)
    jam = V.jam_on_grid(g)
    ok = keep & np.isfinite(jam)
    if ok.sum() < 2:
        raise Missing("no cell of the box has every input")
    score = np.full(elev.shape, np.nan)
    score[ok] = V.ice_candidate(elev[ok], jam[ok])
    return g, score, ok
