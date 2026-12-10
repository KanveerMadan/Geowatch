"""
Amendment 2 §3 inputs that are fixed per place (protocol CHOICE):
- GTSM highest sea level 2005-2024: the highest daily maximum total water level of the GTSM reanalysis (Copernicus
  CDS, the dataset v1's coastal inputs use) per output point, year by year; each year's files are reduced to one
  maximum per point and deleted. A year the dataset does not provide is recorded, never filled.
- IMERG maximum 3-hour rain on record: per IMERG 0.1 degree cell, the largest fixed 3-hour block (00, 03, ... UTC)
  mean intensity x 3 h over 2001-2024 (IMERG V07 half-hourly), year by year.

    python -m validation.v30mb.statics gtsm
    python -m validation.v30mb.statics imerg      (cells listed in the flash manifest)
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import zipfile

import numpy as np

from validation import inputs as I
from validation.v30mb import protocol as P

GDIR = os.path.join(P.CACHE, "gtsm")
IMERG_OUT = os.path.join(P.CACHE, "imerg_max3h.json")
GTSM_TABLE = os.path.join(P.ROOT, "data", "flood", "gtsm_max_2005_2024.npz")


def gtsm_year(y):
    """(x, y, yearly max) of every GTSM output point, or None when the dataset has no data for the year."""
    out = os.path.join(GDIR, f"max_{y}.npz")
    if os.path.exists(out):
        z = np.load(out)
        return z["x"], z["y"], z["m"]
    import cdsapi
    tmp = os.path.join(GDIR, f"tmp_{y}")
    os.makedirs(tmp, exist_ok=True)
    zp = os.path.join(tmp, "dl.zip")
    cdsapi.Client(quiet=True, progress=False).retrieve(I.GTSM_SET, {
        "variable": ["total_water_level"], "experiment": ["reanalysis"], "temporal_aggregation": ["daily_maximum"],
        "year": [str(y)], "month": [f"{m:02d}" for m in range(1, 13)], "version": ["v3"]}, zp)
    ncs = []
    if zipfile.is_zipfile(zp):
        with zipfile.ZipFile(zp) as f:
            for n in f.namelist():
                if n.endswith(".nc") and os.path.basename(n):
                    q = os.path.join(tmp, os.path.basename(n))
                    open(q, "wb").write(f.read(n))
                    ncs.append(q)
    else:
        ncs.append(zp)
    x = yy = m = None
    for q in sorted(ncs):
        xs, ys = I._nc(q, "station_x_coordinate").ravel(), I._nc(q, "station_y_coordinate").ravel()
        w = I._nc(q, "waterlevel")
        with np.errstate(all="ignore"):
            mm = np.nanmax(w, axis=0)
        if x is None:
            x, yy, m = xs, ys, mm
        else:
            if xs.shape != x.shape or np.nanmax(np.abs(xs - x)) > 1e-6:
                raise ValueError(f"GTSM {y}: output points differ between months")
            m = np.fmax(m, mm)
    shutil.rmtree(tmp)
    os.makedirs(GDIR, exist_ok=True)
    np.savez_compressed(out, x=x, y=yy, m=m, months=len(ncs))
    return x, yy, m


def gtsm_all():
    """Run every year; {year: 'ok' or why}."""
    st = {}
    for y in range(P.GTSM_YEARS[0], P.GTSM_YEARS[1] + 1):
        try:
            gtsm_year(y)
            st[y] = "ok"
        except Exception as ex:          # noqa: BLE001
            st[y] = f"{type(ex).__name__}: {str(ex)[:200]}"
        print(y, st[y], flush=True)
    json.dump(st, open(os.path.join(GDIR, "years.json"), "w"), indent=1)
    return st


def gtsm_max(lon, lat):
    """(highest level m 2005-2024, point distance km, years) at the nearest GTSM point with a value. Read from the
    app's table (data/flood/gtsm_max_2005_2024.npz, v1's): checked 9 Dec 2026 against gtsm_all()'s year-by-year
    maxima, same points in the same order, largest difference 4.3e-7 m."""
    z = np.load(GTSM_TABLE, allow_pickle=False)
    x, y, v = (z[k].astype(float) for k in ("lon", "lat", "level_m"))
    km = 111.32 * np.hypot(((x - lon + 180) % 360 - 180) * np.cos(np.radians(lat)), y - lat)
    km = np.where(np.isfinite(v), km, np.inf)
    i = int(np.argmin(km))
    return float(v[i]), float(km[i]), list(range(P.GTSM_YEARS[0], P.GTSM_YEARS[1] + 1))


def imerg_cell(lon, lat):
    return round(np.floor(lon * 10) / 10 + 0.05, 2), round(np.floor(lat * 10) / 10 + 0.05, 2)


def imerg_all(cells):
    """{"lon,lat": {year: max 3 h mm}} for the cells, one Earth Engine call per year."""
    import ee
    out = json.load(open(IMERG_OUT)) if os.path.exists(IMERG_OUT) else {}
    keys = sorted({f"{a},{b}" for a, b in cells})
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([float(k.split(",")[0]), float(k.split(",")[1])]),
                                          {"k": k}) for k in keys])
    for y in range(P.IMERG_YEARS[0], P.IMERG_YEARS[1] + 1):
        if all(str(y) in out.get(k, {}) for k in keys):
            continue
        from validation import guard
        guard.wait(f"imerg {y}")
        c = ee.ImageCollection(I.P.IMERG).filterDate(f"{y}-01-01", f"{y + 1}-01-01").select("precipitation")
        t0 = ee.Date(f"{y}-01-01")
        nb = (366 if y % 4 == 0 else 365) * 8

        def block(k):
            s = t0.advance(ee.Number(k).multiply(3), "hour")
            return c.filterDate(s, s.advance(3, "hour")).mean().multiply(3)
        mx = ee.ImageCollection(ee.List.sequence(0, nb - 1).map(block)).max().rename("m")
        res = mx.reduceRegions(fc, ee.Reducer.first(), scale=11132).getInfo()["features"]
        for f in res:
            v = f["properties"].get("first")
            out.setdefault(f["properties"]["k"], {})[str(y)] = None if v is None else float(v)
        json.dump(out, open(IMERG_OUT + ".tmp", "w"), indent=0, sort_keys=True)
        os.replace(IMERG_OUT + ".tmp", IMERG_OUT)
        print("imerg", y, len(res), flush=True)
    return out


def imerg_year(y):
    """The year's highest fixed 3 h block (mean intensity x 3), as imerg_all computes it."""
    import ee
    c = ee.ImageCollection(I.P.IMERG).filterDate(ee.Date.fromYMD(y, 1, 1), ee.Date.fromYMD(ee.Number(y).add(1), 1, 1)) \
        .select("precipitation")
    t0 = ee.Date.fromYMD(y, 1, 1)
    nb = t0.advance(1, "year").difference(t0, "day").multiply(8)

    def block(k):
        s = t0.advance(ee.Number(k).multiply(3), "hour")
        return c.filterDate(s, s.advance(3, "hour")).mean().multiply(3)
    return ee.ImageCollection(ee.List.sequence(0, nb.subtract(1)).map(block)).max().rename("m")


def imerg_point(lon, lat):
    """The highest 3 h total on record at one point, read now (the app's path; same blocks as imerg_all). One Earth
    Engine request returns every year's maximum (amendment 3 §2: 24 sequential requests took ~440 s)."""
    import ee
    pt = ee.Geometry.Point(list(imerg_cell(lon, lat)))
    ys = ee.List.sequence(P.IMERG_YEARS[0], P.IMERG_YEARS[1]).map(
        lambda y: imerg_year(y).reduceRegion(ee.Reducer.first(), pt, 11132).get("m"))
    v = ys.getInfo()                     # a year with no value is dropped by List.map: never filled
    n = P.IMERG_YEARS[1] - P.IMERG_YEARS[0] + 1
    return None if len(v) != n or any(x is None for x in v) else float(max(v))


def imerg_max(lon, lat):
    """The highest 3 h total on record at the cell, or None if any year is missing (never filled)."""
    d = (json.load(open(IMERG_OUT)) if os.path.exists(IMERG_OUT) else {}).get("%s,%s" % imerg_cell(lon, lat), {})
    ys = [d.get(str(y)) for y in range(P.IMERG_YEARS[0], P.IMERG_YEARS[1] + 1)]
    return None if any(v is None for v in ys) else float(max(ys))


def imerg_check():
    """Amendment 3 §2: the app's one-request imerg_point must equal the IMERG feature of every flash training box."""
    from validation import guard
    from validation.v30mb import features as F
    guard.ee_init()
    man = json.load(open(os.path.join(P.MANIFESTS, "flash_flood.json")))
    boxes = [b for b in man["boxes"] if b["split"] == "train"]
    got, rows = {}, []
    for b in boxes:
        w, s_, e, n = b["lonlat_bounds"]
        cell = imerg_cell((w + e) / 2, (s_ + n) / 2)
        if cell not in got:
            guard.wait(f"imerg check {cell}")
            t0 = time.time()
            got[cell] = imerg_point((w + e) / 2, (s_ + n) / 2)
            print(len(got), cell, got[cell], f"{time.time() - t0:.0f} s", flush=True)
        z = np.load(F.path("flash_flood", b["box"]))["imerg_max3h_mm"]
        old = float(z.flat[0])
        new = got[cell]
        same = (new is None and not np.isfinite(old)) or (new is not None and np.float32(new) == np.float32(old))
        rows.append({"box": b["box"], "cell": list(cell), "feature": old, "app_path": new, "identical": bool(same)})
    res = {"boxes": len(rows), "cells": len(got), "identical": sum(r["identical"] for r in rows),
           "rule": "the stored feature (float32) equals the app path's value cast to float32", "rows": rows}
    out = os.path.join(P.MODELS, "flash_flood_imerg_check.json")
    json.dump(res, open(out, "w"), indent=1, sort_keys=True)
    print(f"{res['identical']} of {res['boxes']} boxes identical ({res['cells']} cells)", flush=True)
    return res


if __name__ == "__main__":
    from validation import guard
    from validation.v21 import protocol as P21
    P21.no_battery_pause()
    if sys.argv[1] == "gtsm":
        gtsm_all()
    elif sys.argv[1] == "imerg-check":
        imerg_check()
    else:
        guard.ee_init()
        man = json.load(open(os.path.join(P.MANIFESTS, "flash_flood.json")))
        cells = set()
        for b in man["boxes"]:
            w, s, e, n = b["lonlat_bounds"]
            cells.add(imerg_cell((w + e) / 2, (s + n) / 2))
        imerg_all(cells)
