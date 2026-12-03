"""M5 coastal. Cells below the event water level that connect to the sea (8 neighbours, from the ocean) score
water level - elevation; every other cell scores below every connected cell (CHOICE: same score minus OFFSET)."""
import numpy as np

from validation.methods.common import N8, baseline

INPUTS = ("elevation_m", "land", "water_level_m")
OFFSET = 1e6


def connected(elev, land, level):
    H, W = elev.shape
    with np.errstate(invalid="ignore"):
        below = land & np.isfinite(elev) & (elev < level)
    out = np.zeros((H, W), bool)
    stack = list(zip(*np.nonzero(~land)))
    while stack:
        r, c = stack.pop()
        for i, j in N8:
            x, y = r + i, c + j
            if 0 <= x < H and 0 <= y < W and below[x, y] and not out[x, y]:
                out[x, y] = True
                stack.append((x, y))
    return out


def candidate(i):
    e, land, lev = np.asarray(i["elevation_m"], float), np.asarray(i["land"], bool), i["water_level_m"]
    if lev is None or not np.isfinite(lev) or land.all():
        return np.full(e.shape, np.nan)            # no water level or no sea in the box: not a score
    s = lev - e
    return np.where(connected(e, land, lev), s, s - OFFSET)


__all__ = ["INPUTS", "baseline", "candidate"]
