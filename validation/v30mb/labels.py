"""
Plan §6 step 2, part 2: each candidate event's reference label on the 30 m grid, tiled into 2 km boxes with part A's
label-only box rule (>= 50 flooded, >= 50 observed non-flooded, >= 60 % observed). The file format is part A's
(validation/v30m/labels.py save/load), under ~/.cache/geowatch/validation_30m_b/labels/.

- Copernicus EMS and Kuro Siwo: part A's reader (B+ rule) unchanged; part A's cached label file is reused when it
  exists (the same code on the same zips).
- UNOSAT (amendment 1 A1): the event's earliest acquisition with a usable FloodExtent + AnalysisExtent pair; every
  area of that date is one AOI. Flooded = FloodExtent polygons, except rows whose text fields say permanent, normal or
  reference water (B+ wording; those are permanent water). Dry cells only inside the AnalysisExtent.
- Sen1Floods11 hand-labelled chips: water (1) / not water (0) / no data (-1) at 10 m, read onto the 30 m grid's 6 m
  sub-cells (nearest 10 m pixel); observed = not no data. Each chip is an AOI tiled from its south-west corner.
- Sentinel-1 labeller (GFD, IBTrACS training events): part A's v3 labeller (round 3, labels_r3) on each 20 km
  square (protocol CHOICE), tiled like part A's plains squares.

    python -m validation.v30mb.labels
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import zlib

import numpy as np

from validation import grid as G
from validation.v30m import labels as LA
from validation.v30mb import protocol as P

LOG = os.path.join(P.CACHE, "labels_log.json")
PART_A_LABELS = os.path.expanduser("~/.cache/geowatch/validation_30m/labels")
S1F_DIR = os.path.join(P.SRC, "sen1floods11", "LabelHand")
S1F_LIST = ("https://storage.googleapis.com/storage/v1/b/sen1floods11/o?prefix=v1.1/data/flood_events/HandLabeled/"
            "LabelHand/&maxResults=1000")


def path(eid):
    return os.path.join(P.LABELS, f"{eid}.npz")


def save(eid, info, boxes):
    os.makedirs(P.LABELS, exist_ok=True)
    arr, metas = {}, []
    for k, (m, f, o, pm) in enumerate(boxes):
        h = hashlib.sha256(f.astype(np.uint8).tobytes() + o.astype(np.uint8).tobytes() + pm.astype(np.uint8).tobytes())
        m = dict(m, box=f"{eid}#{m['aoi']}_{m['i']}_{m['j']}", label_sha256=h.hexdigest())
        metas.append(m)
        arr[f"f{k}"], arr[f"o{k}"], arr[f"p{k}"] = f.astype(np.uint8), o.astype(np.uint8), pm.astype(np.uint8)
    np.savez_compressed(path(eid) + ".tmp.npz", meta=np.array(json.dumps(info | {"boxes": metas})), **arr)
    os.replace(path(eid) + ".tmp.npz", path(eid))


def load(eid):
    z = np.load(path(eid), allow_pickle=False)
    info = json.loads(str(z["meta"]))
    return info, [(m, z[f"f{k}"].astype(bool), z[f"o{k}"].astype(bool), z[f"p{k}"].astype(bool))
                  for k, m in enumerate(info["boxes"])]


# ── Copernicus EMS, Kuro Siwo ─────────────────────────────────────────
def ems_or_kuro(e):
    pa = os.path.join(PART_A_LABELS, f"{e['id']}.npz")
    if os.path.exists(pa):
        shutil.copy(pa, path(e["id"]))
        return load(e["id"])
    from validation.v30m import ems_client as C
    zdir = os.path.join(C.CACHE, "zips")
    before = set(os.listdir(zdir)) if os.path.isdir(zdir) else set()
    info, boxes = LA.harvest_event({"source": e["source"], "code": e.get("code"), "folder": e.get("folder")})
    save(e["id"], info, boxes)
    for d in set(os.listdir(zdir)) - before if os.path.isdir(zdir) else ():
        shutil.rmtree(os.path.join(zdir, d))     # this run's downloads only; zip SHA-256s are in the label file
    return info, boxes


# ── UNOSAT ────────────────────────────────────────────────────────────
def unosat_row_class(row):
    vals = [str(v) for k, v in row.items() if k != "geometry" and isinstance(v, str)]
    t = " ".join(vals).lower()
    if any(w in t for w in P.OLD_PERM_WORDS) and not any(w in t for w in P.OLD_FLOOD_WORDS):
        return "perm"
    if any(w in t for w in P.OLD_PERM_WORDS) and any(w in t for w in P.OLD_NOT_FLOOD_WORDS):
        return "perm"
    return "flood"


def unosat(e, inv):
    from validation.v30mb import unosat as U
    rec = inv.get(e["code"]) or {}
    pairs = rec.get("pairs") or []
    if not pairs:
        return {"why": "no usable FloodExtent + AnalysisExtent pair: " + "; ".join(rec.get("why", [])[:5])}, []
    first = min(p["date"] for p in pairs)
    use = sorted([p for p in pairs if p["date"] == first], key=lambda p: (p["area"], p["flood"]))
    rows = []
    for k, p in enumerate(use):
        sha = U.fetch(e["code"], p, "flood") | U.fetch(e["code"], p, "extent")
        fl = U.polygons(U.local(e["code"], p, "flood"))
        cls = [unosat_row_class(r) for r in fl.drop(columns="geometry").to_dict("records")]
        aoi = LA.union(U.polygons(U.local(e["code"], p, "extent")).geometry)
        rows.append({"aoi": k + 1, "aoi_name": p["area"] or os.path.basename(p["flood"]),
                     "product": f"{p['sensor_name']} {p['date']}", "layout": "UNOSAT",
                     "sources": [{"zip": p["zip"], "flood": p["flood"], "extent": p["extent"], "sha256": sha}],
                     "flood": LA.union([g for g, c in zip(fl.geometry, cls) if c == "flood"]),
                     "perm": LA.union([g for g, c in zip(fl.geometry, cls) if c == "perm"]), "aoi_poly": aoi,
                     "acquired": p["date"], "sensor": p["sensor_name"]})
        for f in p["flood_members"]:       # large; re-fetchable by URL and checked by SHA-256
            q = os.path.join(U.LAYERS, e["code"], os.path.basename(f))
            if os.path.exists(q):
                os.remove(q)
    return tile_rows(e["id"], rows)


def tile_rows(eid, rows):
    from shapely.ops import unary_union
    good = [r for r in rows if r["aoi_poly"] is not None and r["flood"] is not None]
    info = {"aois": [{k: r.get(k) for k in ("aoi", "aoi_name", "product", "layout", "sources", "acquired", "sensor")}
                     for r in rows]}
    if not good:
        return info | {"why": "no AOI with flood polygons and a stated extent"}, []
    c = unary_union([r["aoi_poly"] for r in good]).centroid
    crs = G.utm_crs(c.x, c.y)
    earlier, boxes, dropped = [], [], 0
    for r in good:
        bs, dd, a = LA.tile_aoi(r, crs, earlier)
        boxes += bs
        dropped += dd
        earlier.append(a)
    info.update(crs=crs, aoi_union_wkt=unary_union([r["aoi_poly"] for r in good]).wkt, n_label_boxes=len(boxes),
                dropped_overlap=dropped, centre=[c.x, c.y])
    return info, boxes


# ── Sen1Floods11 hand-labelled chips ──────────────────────────────────
def s1f11_files(event_name):
    import requests
    os.makedirs(S1F_DIR, exist_ok=True)
    idx = os.path.join(S1F_DIR, "index.json")
    if not os.path.exists(idx):
        items, url = [], S1F_LIST
        while url:
            j = requests.get(url, timeout=120).json()
            items += [{"name": i["name"], "link": i["mediaLink"], "md5": i.get("md5Hash")} for i in j.get("items", [])]
            url = S1F_LIST + "&pageToken=" + j["nextPageToken"] if j.get("nextPageToken") else None
        json.dump(items, open(idx, "w"), indent=0)
    items = json.load(open(idx))
    pre = event_name.replace(" ", "-").lower() + "_"
    out = []
    for i in items:
        b = os.path.basename(i["name"])
        if not b.lower().startswith(pre):
            continue
        p = os.path.join(S1F_DIR, b)
        if not os.path.exists(p):
            r = requests.get(i["link"], timeout=120)
            r.raise_for_status()
            open(p + ".tmp", "wb").write(r.content)
            os.replace(p + ".tmp", p)
        out.append(p)
    return sorted(out)


def s1f11(e):
    import rasterio
    from pyproj import Transformer
    files = s1f11_files(e["name"])
    if not files:
        return {"why": "no hand-labelled chip found for the event"}, []
    with rasterio.open(files[0]) as d:
        c = d.xy(d.height // 2, d.width // 2)
        crs0 = d.crs
    crs = G.utm_crs(*Transformer.from_crs(crs0, 4326, always_xy=True).transform(*c))
    boxes, aois = [], []
    n, S, sub = P.BOX_CELLS, P.BOX_SIDE_M, P.SUB
    for k, f in enumerate(files):
        with rasterio.open(f) as d:
            a = d.read(1)
            to_src = Transformer.from_crs(crs, d.crs, always_xy=True).transform
            to_utm = Transformer.from_crs(d.crs, crs, always_xy=True).transform
            xs, ys = to_utm(*np.array([d.xy(0, 0, offset="ul"), d.xy(d.height - 1, d.width - 1, offset="lr")]).T)
            x0, y0 = float(min(xs)), float(min(ys))
            nx, ny = int((max(xs) - x0) // S), int((max(ys) - y0) // S)
            inv = ~d.transform
            aois.append({"aoi": k + 1, "aoi_name": os.path.basename(f), "product": "Sen1Floods11 LabelHand",
                         "layout": "Sen1Floods11", "sources": [{"file": os.path.basename(f)}]})
            for j in range(ny):
                for i in range(nx):
                    bx0, by1 = x0 + i * S, y0 + (j + 1) * S
                    q = (np.arange(n * sub) + 0.5) * (P.CELL_M / sub)
                    X, Y = np.meshgrid(bx0 + q, by1 - q)
                    sx, sy = to_src(X.ravel(), Y.ravel())
                    cc, rr = inv * (np.asarray(sx), np.asarray(sy))
                    rr, cc = np.floor(rr).astype(int), np.floor(cc).astype(int)
                    ok = (rr >= 0) & (rr < d.height) & (cc >= 0) & (cc < d.width)
                    v = np.full(rr.shape, -1)
                    v[ok] = a[rr[ok], cc[ok]]
                    v = v.reshape(n, sub, n, sub)
                    obs = (v >= 0).mean(axis=(1, 3)) >= P.COVER_MIN
                    fld = ((v == 1).mean(axis=(1, 3)) >= P.COVER_MIN) & obs
                    pml = np.zeros_like(obs)
                    nf, nd = int(fld.sum()), int((obs & ~fld).sum())
                    if nf < P.MIN_FLOODED or nd < P.MIN_DRY or obs.mean() < P.MIN_OBSERVED_LAND:
                        continue
                    meta = {"aoi": k + 1, "i": i, "j": j, "crs": crs,
                            "transform": [P.CELL_M, 0.0, bx0, 0.0, -P.CELL_M, by1], "shape": [n, n],
                            "label_flooded": nf, "label_observed_dry": nd, "label_observed": float(obs.mean())}
                    boxes.append((meta, fld, obs, pml))
    return {"aois": aois, "crs": crs, "n_label_boxes": len(boxes), "dropped_overlap": 0,
            "acquired": e["date"][0]}, boxes


# ── Sentinel-1 labeller (training) ────────────────────────────────────
def squares(e, ee):
    """[(w, s, e, n)] lon/lat 20 km squares of a training event (protocol CHOICE)."""
    from pyproj import Transformer
    if e["source"].endswith("(IBTrACS)"):
        cs = [tuple(e["centre"])]
    else:
        img = ee.ImageCollection(P.GFD).filter(ee.Filter.eq("id", e["gfd_id"])).first()
        fp = img.geometry().bounds().getInfo()["coordinates"][0]
        w, s = min(x for x, _ in fp), min(y for _, y in fp)
        en, nn = max(x for x, _ in fp), max(y for _, y in fp)
        d = P.GFD_LATTICE_DEG
        x0, y1 = np.floor(w / d) * d, np.ceil(nn / d) * d
        nx, ny = int(np.ceil((en - x0) / d)), int(np.ceil((y1 - s) / d))
        fl = img.select("flooded").unmask(0).And(img.select("jrc_perm_water").unmask(0).eq(0)).rename("f").toFloat()
        fr = fl.reduceResolution(ee.Reducer.mean(), bestEffort=True, maxPixels=65536).reproject(
            crs="EPSG:4326", crsTransform=[d, 0, x0, 0, -d, y1])
        from affine import Affine
        from susceptibility.hydro_rasters import compute_pixels
        a = compute_pixels(fr, Affine(d, 0, x0, 0, -d, y1), (ny, nx), "EPSG:4326", "gfd lattice")["f"]
        cells = [(float(x0 + (i + 0.5) * d), float(y1 - (j + 0.5) * d)) for j, i in zip(*np.nonzero(
            np.nan_to_num(a) >= P.GFD_MIN_SHARE))]
        cells.sort()
        rg = np.random.default_rng([P.SEED, zlib.crc32(e["id"].encode())])
        cs = [cells[k] for k in rg.permutation(len(cells))[:P.GFD_SQUARES]]
    out = []
    for lon, lat in cs:
        crs = G.utm_crs(lon, lat)
        x, y = Transformer.from_crs(4326, crs, always_xy=True).transform(lon, lat)
        h = P.SQUARE_M / 2
        back = Transformer.from_crs(crs, 4326, always_xy=True).transform
        xs, ys = back([x - h, x + h, x - h, x + h], [y - h, y - h, y + h, y + h])
        out.append((min(xs), min(ys), max(xs), max(ys)))
    return out


def s1_event(e, ee):
    from validation.v30m import plains as PL
    PL._r3()
    from experiments.flood_round3 import labels_r3 as R
    from susceptibility.hydro_rasters import utm_grid
    sq = squares(e, ee)
    if not sq:
        return {"why": f"no {P.GFD_LATTICE_DEG} degree cell of the footprint has >= 1 % GFD flooded share"}, []
    boxes, aois, whys = [], [], []
    for k, (w, s, en, nn) in enumerate(sq):
        t, shape, crs = utm_grid((w, s, en, nn), P.CELL_M)
        try:
            obs = R.observability(ee, t, shape, crs)
            lab = R.s1_label(ee, [w, s, en, nn], e["date"][0], e["date"][1], t, shape, crs)
        except LookupError as ex:
            whys.append(str(ex))
            continue
        y = R.s1_states(lab, obs)
        g = {"crs": crs, "transform": list(t)[:6], "shape": list(shape)}
        bs = PL.tile_label(y, g, k + 1, R)
        boxes += bs
        aois.append({"aoi": k + 1, "aoi_name": f"square {k + 1}", "product": "Sentinel-1 v3 label", "layout": "S1v3",
                     "sources": [{"square": [w, s, en, nn], "window": e["date"], "passes": lab["passes"],
                                  "baselines": lab["baselines"]}],
                     "flooded_cells": int((y == R.FLOODED).sum()), "dry_cells": int((y == R.DRY).sum())})
    if not aois:
        return {"why": "no Sentinel-1 label: " + "; ".join(whys)}, []
    return {"aois": aois, "crs": boxes[0][0]["crs"] if boxes else None, "n_label_boxes": len(boxes),
            "dropped_overlap": 0, "squares": sq, "not_labelled": whys}, boxes


# ── run ───────────────────────────────────────────────────────────────
def wanted(e):
    """Events whose label is needed: not excluded, and in scope or still untyped (step 3)."""
    return not e["reasons"] and (e.get("type") in P.TYPES or e.get("type") is None)


def training_order(events, source):
    ev = sorted((e for e in events if e["source"] == source and wanted(e)), key=lambda e: e["id"])
    rg = np.random.default_rng([P.SEED, zlib.crc32(source.encode())])
    return [ev[k] for k in rg.permutation(len(ev))]


def run():
    from validation import guard
    cand = json.load(open(os.path.join(P.CACHE, "candidates.json")))
    evs = cand["events"]
    from validation.v30mb import unosat as U
    inv = json.load(open(U.INV)) if os.path.exists(U.INV) else {}
    log = json.load(open(LOG)) if os.path.exists(LOG) else {}
    todo = [e for e in evs if wanted(e) and not e.get("automatic")]
    for src in ("Sentinel-1 labeller (GFD)", "Sentinel-1 labeller (IBTrACS)"):
        n = 0
        for e in training_order(evs, src):
            if n >= P.TRAIN_EVENTS:
                break
            todo.append(e)
            n += 1
    ee = None
    for e in todo:
        if e["id"] in log and (log[e["id"]].get("ok") or log[e["id"]].get("tries", 0) >= 2):
            continue
        guard.wait(e["id"])
        try:
            if e["source"] in ("Copernicus EMS", "Kuro Siwo"):
                info, boxes = ems_or_kuro(e)
            elif e["source"] == "UNOSAT":
                info, boxes = unosat(e, inv)
            elif e["source"] == "Sen1Floods11 hand-labelled":
                info, boxes = s1f11(e)
            else:
                if ee is None:
                    ee = guard.ee_init()
                info, boxes = s1_event(e, ee)
            if e["source"] not in ("Copernicus EMS", "Kuro Siwo"):
                save(e["id"], info, boxes)
            log[e["id"]] = {"ok": True, "boxes": len(boxes), "why": info.get("why")}
        except Exception as ex:          # noqa: BLE001
            log[e["id"]] = {"ok": False, "error": f"{type(ex).__name__}: {str(ex)[:200]}",
                            "tries": log.get(e["id"], {}).get("tries", 0) + 1}
        json.dump(log, open(LOG + ".tmp", "w"), indent=1, sort_keys=True)
        os.replace(LOG + ".tmp", LOG)
        print(e["id"], e.get("type"), log[e["id"]], flush=True)


if __name__ == "__main__":
    from validation import guard
    from validation.v21 import protocol as P21
    guard.single_job()
    P21.no_battery_pause()
    run()
