"""
HAND on FABDEM (§3 feature 1), with NumPy and the standard library only, so the validation and the hosted app run
the same code.

Flow: priority-flood from the window edge and from no-data cells; each cell drains to its steepest lower neighbour on
the filled surface, and a cell with none (a flat or a filled pit) to the neighbour the flood reached it from. Drains:
cells whose upstream area is at least 10 km2, with MERIT Hydro's upstream area added where a river enters the window
edge. HAND = elevation minus the elevation of the first drain downstream. A cell whose path leaves the window without
meeting a drain is missing.
"""
from __future__ import annotations

import heapq
from array import array

import numpy as np

N8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


def flood(dem):
    """(filled surface, pop order, flood parent) of the priority flood. Order lists finite cells, outlets first;
    parent[i] = -1 for the seeds."""
    a = np.asarray(dem, np.float64)
    H, W = a.shape
    ok = np.isfinite(a)
    seed = np.zeros_like(ok)
    seed[0, :] = seed[-1, :] = seed[:, 0] = seed[:, -1] = True
    pad = np.pad(~ok, 1, constant_values=False)
    for i, j in N8:
        seed |= pad[1 + i:H + 1 + i, 1 + j:W + 1 + j]
    seed &= ok
    N = H * W
    flat = array("d", a.ravel().tobytes())
    fill = array("d", bytes(8 * N))
    for k in np.flatnonzero(~ok.ravel()).tolist():
        fill[k] = float("nan")
    parent = array("q", np.full(N, -1, np.int64).tobytes())
    done = bytearray((~ok).ravel().astype(np.uint8).tobytes())
    h = []
    for k in np.flatnonzero(seed.ravel()).tolist():
        h.append((flat[k], k))
        done[k] = 1
        fill[k] = flat[k]
    heapq.heapify(h)
    order = array("q")
    push, pop = heapq.heappush, heapq.heappop
    offs = [(i, j) for i, j in N8]
    while h:
        v, k = pop(h)
        order.append(k)
        r, c = divmod(k, W)
        for i, j in offs:
            x, y = r + i, c + j
            if 0 <= x < H and 0 <= y < W:
                q = x * W + y
                if not done[q]:
                    done[q] = 1
                    f = flat[q] if flat[q] > v else v
                    fill[q] = f
                    parent[q] = k
                    push(h, (f, q))
    return (np.frombuffer(fill, np.float64).reshape(H, W).copy(), np.frombuffer(order, np.int64).copy(),
            np.frombuffer(parent, np.int64).copy())


def receivers(fill, parent, cell_m):
    """Steepest lower neighbour on the filled surface; else the flood parent; -1 at an outlet."""
    H, W = fill.shape
    z = np.where(np.isfinite(fill), fill, np.inf)
    code = np.full((H, W), -1, np.int8)
    drop = np.zeros((H, W))
    for n, (i, j) in enumerate(N8):
        rs, re, cs, ce = max(0, -i), H - max(0, i), max(0, -j), W - max(0, j)
        with np.errstate(invalid="ignore"):
            d = z[rs:re, cs:ce] - z[rs + i:re + i, cs + j:ce + j]
            d /= cell_m * (np.sqrt(2.0) if i and j else 1.0)
            m = np.isfinite(d)
            m &= d > drop[rs:re, cs:ce]
        drop[rs:re, cs:ce][m] = d[m]
        code[rs:re, cs:ce][m] = n
        del d, m
    offs = np.array([i * W + j for i, j in N8] + [0], np.int64)
    c = code.ravel()
    return np.where(c >= 0, np.arange(H * W, dtype=np.int64) + offs[c], parent)


def hand(dem, upa, cell_m, channel_km2=10.0):
    """(HAND, upstream area km2) on the window. upa: MERIT upstream area on the same grid (used at the edge only)."""
    dem = np.asarray(dem, np.float64)
    H, W = dem.shape
    ok = np.isfinite(dem)
    fill, order, parent = flood(dem)
    rcv = receivers(fill, parent, cell_m)
    edge = np.zeros((H, W), bool)
    edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
    u = np.asarray(upa, np.float64)
    inflow = np.where(edge & ok & np.isfinite(u) & (u >= channel_km2), np.nan_to_num(u), 0.0)
    acc = array("d", (np.where(ok, cell_m * cell_m / 1e6, 0.0) + inflow).ravel().tobytes())
    rl = array("q", rcv.astype(np.int64).tobytes())
    ol = array("q", order.tobytes())
    del fill, parent, rcv, inflow
    for k in reversed(ol):                       # upstream before downstream
        t = rl[k]
        if t >= 0:
            acc[t] += acc[k]
    accm = np.frombuffer(acc, np.float64).copy()
    dl = bytearray(((accm >= channel_km2) & ok.ravel()).astype(np.uint8).tobytes())
    el = array("d", dem.ravel().tobytes())
    ref = array("d", np.full(H * W, np.nan).tobytes())
    for k in ol:                                 # downstream before upstream
        if dl[k]:
            ref[k] = el[k]
        else:
            t = rl[k]
            if t >= 0:
                ref[k] = ref[t]
    out = dem.ravel() - np.frombuffer(ref, np.float64)
    out[~ok.ravel()] = np.nan
    return out.reshape(H, W), accm.reshape(H, W)
