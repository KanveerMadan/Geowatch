"""Shared pieces of the candidate and baseline methods. A missing (NaN) input cell always gives a NaN score."""
from __future__ import annotations

import heapq

import numpy as np

N8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def z(a):
    """z-score over the box's finite cells. CHOICE: a measured layer with one value over the whole box (IMERG is
    0.1 degrees, an EMS box 8 km) has z = 0 everywhere, since it cannot rank cells. No finite cell -> all NaN."""
    a = np.asarray(a, np.float64)
    m = np.isfinite(a)
    if not m.any():
        return np.full(a.shape, np.nan)
    sd = a[m].std()
    if sd < 1e-12 * max(1.0, abs(a[m].mean())):
        return np.where(m, 0.0, np.nan)
    return (a - a[m].mean()) / sd


def log_area(upa_km2):
    """log10 of the upstream area; not positive -> missing."""
    a = np.asarray(upa_km2, np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(a > 0, np.log10(np.where(a > 0, a, 1)), np.nan)


def baseline(inputs):
    """Every classification type's baseline: -elevation."""
    return -np.asarray(inputs["elevation_m"], np.float64)


def fill(dem):
    """Priority-flood depression filling. The box edge and no-data cells drain; no-data stays NaN."""
    a = np.asarray(dem, np.float64)
    H, W = a.shape
    ok = np.isfinite(a)
    out = a.copy()
    done = ~ok
    h = []
    for r in range(H):
        for c in range(W):
            if ok[r, c] and (r in (0, H - 1) or c in (0, W - 1)
                             or any(not ok[r + i, c + j] for i, j in N8)):
                h.append((a[r, c], r, c))
                done[r, c] = True
    heapq.heapify(h)
    while h:
        v, r, c = heapq.heappop(h)
        for i, j in N8:
            x, y = r + i, c + j
            if 0 <= x < H and 0 <= y < W and not done[x, y]:
                done[x, y] = True
                out[x, y] = max(a[x, y], v)
                heapq.heappush(h, (out[x, y], x, y))
    return out


def sink_depth(dem):
    return fill(dem) - np.asarray(dem, np.float64)


def steepest_path(dem, start):
    """D8 steepest-descent cells from `start` (row, col) to the grid edge on the filled surface (a flat or filled
    cell is left towards its priority-flood parent, so the path always leaves the box)."""
    a = np.asarray(dem, np.float64)
    H, W = a.shape
    ok = np.isfinite(a)
    if not ok[start]:
        return []
    f = fill(a)
    # parent = the neighbour from which the flood reached the cell; it is never higher on the filled surface
    parent = {}
    done = ~ok
    h = []
    for r in range(H):
        for c in range(W):
            if ok[r, c] and (r in (0, H - 1) or c in (0, W - 1)
                             or any(not ok[r + i, c + j] for i, j in N8)):
                h.append((a[r, c], r, c))
                done[r, c] = True
    heapq.heapify(h)
    while h:
        _, r, c = heapq.heappop(h)
        for i, j in N8:
            x, y = r + i, c + j
            if 0 <= x < H and 0 <= y < W and not done[x, y]:
                done[x, y] = True
                parent[(x, y)] = (r, c)
                heapq.heappush(h, (max(a[x, y], f[r, c]), x, y))
    path, seen, p = [start], {start}, tuple(start)
    while True:
        r, c = p
        if r in (0, H - 1) or c in (0, W - 1):
            return path
        best, drop = None, 0.0
        for i, j in N8:
            x, y = r + i, c + j
            if ok[x, y] and (x, y) not in seen:
                d = (f[r, c] - f[x, y]) / np.hypot(i, j)
                if d > drop:
                    best, drop = (x, y), d
        nxt = best or parent.get(p)
        if nxt is None or nxt in seen:
            return path
        path.append(nxt)
        seen.add(nxt)
        p = nxt
