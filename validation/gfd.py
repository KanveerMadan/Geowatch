"""
Global Flood Database labels (§3, §3a). One event at a time: download the event's public zip, find the
largest connected flooded patch, cut the 20 km box, keep the small chip, delete the zip. No input layer
and no score is read here.

    python -m validation.gfd harvest
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.request
import zipfile

import numpy as np

from validation import grid as G
from validation import guard
from validation import protocol as P

META = os.path.join(P.CACHE, "gfd_meta.json")
BANDS = ("flooded", "duration", "clear_views", "clear_perc", "jrc_perm_water")


def events():
    """Every GFD event with its cause group, date and DFO cause."""
    out = []
    for p in json.load(open(META)):
        iid = p["iid"]
        m = re.search(r"From_(\d{8})_to_(\d{8})", iid)
        a, b = (dt.date(int(x[:4]), int(x[4:6]), int(x[6:])).isoformat() for x in m.groups())
        g, why = P.cause_group(p.get("dfo_main_cause"))
        out.append({"id": f"gfd_{p['id']}", "iid": iid, "source": "GFD v1", "cause": p.get("dfo_main_cause"),
                    "began": a, "ended": b, "group": g, "group_reason": why, "country": p.get("dfo_country"),
                    "url": f"{P.GFD_BUCKET}/{iid}.zip"})
    return sorted(out, key=lambda e: e["id"])


def chip_path(e):
    return os.path.join(P.LABELS, f"{e['id']}.npz")


def label_sha(z) -> str:
    h = hashlib.sha256()
    for k in ("flooded", "clear_perc", "perm"):
        h.update(np.ascontiguousarray(z[k]).tobytes())
    return h.hexdigest()


class _Tiles:
    """Export tiles of one event (Earth Engine splits large images) read as one raster on their common grid."""

    def __init__(self, tifs):
        import rasterio
        from affine import Affine
        self.ds = [rasterio.open(t) for t in tifs]
        a = self.ds[0]
        dx, dy = a.transform.a, a.transform.e
        x0, y0 = min(d.transform.c for d in self.ds), max(d.transform.f for d in self.ds)
        self.off = []
        for d in self.ds:
            if abs(d.transform.a - dx) > 1e-12 or abs(d.transform.e - dy) > 1e-12 or d.crs != a.crs:
                raise ValueError("tiles on different grids")
            c, r = (d.transform.c - x0) / dx, (d.transform.f - y0) / dy
            if abs(c - round(c)) > 1e-3 or abs(r - round(r)) > 1e-3:
                raise ValueError("tiles are not aligned")
            self.off.append((int(round(r)), int(round(c))))
        self.height = max(o[0] + d.height for o, d in zip(self.off, self.ds))
        self.width = max(o[1] + d.width for o, d in zip(self.off, self.ds))
        self.transform = Affine(dx, 0.0, x0, 0.0, dy, y0)
        self.crs, self.descriptions, self.nodata = a.crs, a.descriptions, a.nodata

    def read(self, b, window):
        from rasterio.windows import Window
        r0, c0, h, w = (int(v) for v in (window.row_off, window.col_off, window.height, window.width))
        out = np.full((h, w), np.nan, np.float32)
        for (ro, co), d in zip(self.off, self.ds):
            a, e = max(r0, ro), min(r0 + h, ro + d.height)
            f, g = max(c0, co), min(c0 + w, co + d.width)
            if a < e and f < g:
                out[a - r0:e - r0, f - c0:g - c0] = d.read(b, window=Window(f - co, a - ro, g - f, e - a))
        return out

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for d in self.ds:
            d.close()


def _cut(tifs):
    import rasterio
    from pyproj import Transformer
    with _Tiles(tifs) as ds:
        names = [d or "" for d in ds.descriptions]
        bi = {b: (names.index(b) + 1 if b in names else BANDS.index(b) + 1) for b in BANDS}
        H, W = ds.height, ds.width
        rows = []
        step = 2048
        for r0 in range(0, H, step):
            win = rasterio.windows.Window(0, r0, W, min(step, H - r0))
            f, p = ds.read(bi["flooded"], window=win), ds.read(bi["jrc_perm_water"], window=win)
            rows.append(np.packbits((f == 1) & (p != 1), axis=1))
        ok = np.unpackbits(np.concatenate(rows), axis=1, count=W).astype(bool)
        del rows
        patch = G.largest_patch(ok)
        if patch is None:
            return {"why": "no flooded cell outside permanent water"}
        r, c, n = patch
        lon, lat = ds.transform * (c + 0.5, r + 0.5)
        g = G.box_grid(lon, lat, P.GFD_SIDE_M, P.GFD_CELL_M)
        clon, clat = G.cell_lonlat(g)
        if ds.crs and ds.crs.to_epsg() != 4326:
            clon, clat = Transformer.from_crs(4326, ds.crs, always_xy=True).transform(clon, clat)
        inv = ~ds.transform
        cc, rr = inv * (clon, clat)
        ri, ci = np.floor(rr).astype(int), np.floor(cc).astype(int)
        inside = (ri >= 0) & (ri < H) & (ci >= 0) & (ci < W)
        r0, r1 = max(0, ri.min()), min(H, ri.max() + 1)
        c0, c1 = max(0, ci.min()), min(W, ci.max() + 1)
        win = rasterio.windows.Window(c0, r0, c1 - c0, r1 - r0)
        out = {}
        for k, b in (("flooded", "flooded"), ("clear_perc", "clear_perc"), ("perm", "jrc_perm_water")):
            a = ds.read(bi[b], window=win).astype(np.float32)
            v = np.full(ri.shape, np.nan, np.float32)
            v[inside] = a[ri[inside] - r0, ci[inside] - c0]
            out[k] = v
        out.update(centre=(float(lon), float(lat)), patch_cells=n, grid=g, nodata=str(ds.nodata))
        return out


def harvest(only=None):
    guard.single_job()
    os.makedirs(P.LABELS, exist_ok=True)
    order = ("snowmelt", "flash_flood", "coastal", "fluvial")
    todo = [e for e in events() if e["group"] in order and not os.path.exists(chip_path(e))
            and (only is None or e["id"] in only)]
    todo.sort(key=lambda e: (order.index(e["group"]), e["id"]))
    print(len(todo), "events to harvest", flush=True)
    for k, e in enumerate(todo):
        guard.wait(e["id"])
        try:
            with tempfile.TemporaryDirectory(dir=P.CACHE) as tmp:
                zp = os.path.join(tmp, "e.zip")
                req = urllib.request.Request(e["url"], headers={"User-Agent": "research-client"})
                with urllib.request.urlopen(req, timeout=300) as r, open(zp, "wb") as fh:
                    while chunk := r.read(1 << 20):
                        fh.write(chunk)
                sha = hashlib.sha256(open(zp, "rb").read()).hexdigest()
                with zipfile.ZipFile(zp) as z:
                    tifs = [n for n in z.namelist() if n.lower().endswith(".tif")]
                if not tifs:
                    raise ValueError("no raster in the zip")
                res = _cut([f"/vsizip/{zp}/{t}" for t in sorted(tifs)])
            meta = {"event": e["id"], "zip_sha256": sha, "why": res.get("why"), "centre": res.get("centre"),
                    "patch_cells": res.get("patch_cells"), "grid": res.get("grid"), "nodata": res.get("nodata")}
            arr = {k2: res[k2] for k2 in ("flooded", "clear_perc", "perm") if k2 in res}
            np.savez_compressed(chip_path(e) + ".tmp.npz", meta=np.array(json.dumps(meta)), **arr)
            os.replace(chip_path(e) + ".tmp.npz", chip_path(e))
            if k % 20 == 0:
                print(k, e["id"], res.get("patch_cells"), res.get("why"), flush=True)
        except Exception as ex:          # noqa: BLE001  (left missing; the one retry is a second run)
            print("FAILED", e["id"], type(ex).__name__, str(ex)[:160], flush=True)
    print("harvest done", flush=True)


if __name__ == "__main__":
    harvest(set(sys.argv[2:]) or None)
