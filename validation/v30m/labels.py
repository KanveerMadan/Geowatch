"""
§2 and §3, step 2 part 2: each candidate event's reference labels on the 30 m grid, tiled into 2 km boxes.

Per AOI of an event: the AOI (the event's mapped area) is tiled with a fixed lattice of 67 x 30 m boxes anchored at the
AOI's south-west corner (UTM). Each box intersecting the AOI is rasterised from the label polygons on a 6 m sub-grid;
a 30 m cell is flooded / observed / permanent water when at least half of its area is (§3). The label-only part of the
box rule is applied here (>= 50 flooded, >= 50 observed non-flooded, >= 60 % observed); the rest (permanent water,
land, built-up) needs inputs and is in validation/v30m/qa.py.

    python -m validation.v30m.labels        -> ~/.cache/geowatch/validation_30m/labels/<event>.npz
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys

import numpy as np

from validation import grid as G
from validation.v30m import ems_client as C
from validation.v30m import protocol as P

KURO = os.path.join(P.CACHE, "src", "kurosiwo", "polygons")
NEW_FLOOD, NEW_AOI = "observedEventA", "areaOfInterestA"
OLD_FLOOD, OLD_AOI = "crisis_information_poly", "area_of_interest"
# 2016-2021 layout: the same observed-event layer under its older name (observed_event_a, with v1's `notation`
# field) and area_of_interest_a; read with v1's rule unchanged, like 2022+ (a data-access fix, FLOOD_30M_PLAN.md §8).
MID_FLOOD = "observed_event_a"


# ── reading polygons ───────────────────────────────────────────────────
def read(path):
    """GeoDataFrame in lon/lat, valid geometries (polygons only)."""
    import pyogrio
    from shapely import make_valid
    df = pyogrio.read_dataframe(path)
    if df.crs is not None and df.crs.to_epsg() != 4326:
        df = df.to_crs(4326)
    df = df[df.geometry.notna()].copy()
    df["geometry"] = [make_valid(g) for g in df.geometry]
    df = df[[g.geom_type in ("Polygon", "MultiPolygon", "GeometryCollection") for g in df.geometry]]
    return df


def union(geoms):
    from shapely.geometry import MultiPolygon, Polygon
    from shapely.ops import unary_union
    ps = []
    for g in geoms:
        for x in getattr(g, "geoms", [g]):
            if isinstance(x, (Polygon, MultiPolygon)) and not x.is_empty:
                ps.append(x)
    return unary_union(ps) if ps else None


def old_value_class(v):
    """The owner's pre-2022 rule on one field value: 'flood', 'perm' or None."""
    s = str(v or "").strip()
    t = s.lower()
    if s in P.OLD_EXTRA_FLOOD_VALUES:
        return "flood"
    if any(w in t for w in P.OLD_FLOOD_WORDS) and not any(w in t for w in P.OLD_NOT_FLOOD_WORDS):
        return "flood"
    if any(w in t for w in P.OLD_PERM_WORDS):
        return "perm"
    return None


def old_row_class(row):
    """A polygon is flooded if any of its subtype / interpret / water_type values is flooded; else permanent water if
    any is; else neither (dry where observed)."""
    cl = [old_value_class(row.get(f)) for f in P.OLD_FIELDS if f in row]
    return "flood" if "flood" in cl else ("perm" if "perm" in cl else None)


def product_key(title):
    """(kind rank, monitoring number, sheet) from a product title; kind rank 0 delineation, 1 grading, None other."""
    t = title.strip()
    kind = t.split()[0].lower() if t else ""
    rank = {"delineation": 0, "grading": 1}.get(kind)
    m = re.search(r"monit\s*0*(\d+)", t, flags=re.I)
    return rank, int(m.group(1)) if m else 0, t


def ems_aoi_labels(code):
    """[{aoi, product, flood, aoi_poly, perm, layout, sources: [{zip, zip_sha256}]}] for each AOI of an activation, or
    with 'why' when the AOI gives no label."""
    pg = C.page(code)
    out = []
    for aoi in sorted({p["aoi"] for p in pg["products"]}):
        groups = {}
        for p in pg["products"]:
            if p["aoi"] != aoi:
                continue
            rank, mon, _ = product_key(p["title"])
            if rank is None:
                continue
            groups.setdefault((rank, mon), []).append(p)
        row = {"aoi": aoi, "aoi_name": next(p["aoi_name"] for p in pg["products"] if p["aoi"] == aoi)}
        for key in sorted(groups):
            sheets = sorted(groups[key], key=lambda p: p["zip"])
            fl, ao, pm, srcs, layout = [], [], [], [], None
            for p in sheets:
                files, meta = C.layers(p["zip"], (NEW_FLOOD, NEW_AOI, OLD_FLOOD, OLD_AOI, MID_FLOOD))
                srcs.append({"zip": p["zip"], "zip_sha256": meta["zip_sha256"], "title": p["title"]})
                names = list(files)
                fnew = [n for n in names if (NEW_FLOOD in n or MID_FLOOD in n) and "previous" not in n.lower()
                        and n.endswith((".shp", ".json"))]
                fold = [n for n in names if OLD_FLOOD in n and n.endswith(".shp")]
                anew = [n for n in names if (NEW_AOI in n or (MID_FLOOD in "".join(fnew) and OLD_AOI in n))
                        and n.endswith((".shp", ".json"))]
                aold = [n for n in names if OLD_AOI in n and n.endswith(".shp")]
                if fnew:
                    layout = layout or ("2022+" if any(NEW_FLOOD in n for n in fnew) else "2016-2021")
                    shp = [n for n in fnew if n.endswith(".shp")] or fnew
                    df = read(files[shp[0]])
                    fl += [g for g, v in zip(df.geometry, df.get("notation", [None] * len(df)))
                           if v in P.EMS_FLOODED_NEW]
                    a = [n for n in anew if n.endswith(".shp")] or anew
                    if a:
                        ao += list(read(files[a[0]]).geometry)
                elif fold:
                    layout = layout or "pre-2022"
                    df = read(files[fold[0]])
                    for _, r in df.iterrows():
                        c = old_row_class(r)
                        if c == "flood":
                            fl.append(r.geometry)
                        elif c == "perm":
                            pm.append(r.geometry)
                    if aold:
                        ao += list(read(files[aold[0]]).geometry)
            if layout is None:
                continue                      # no flood layer in this product: the next one (v1's rule)
            row.update(product=f"{'DEL' if key[0] == 0 else 'GRA'} monitoring {key[1]}", layout=layout,
                       sources=srcs, flood=union(fl), aoi_poly=union(ao), perm=union(pm))
            if row["aoi_poly"] is None:
                row["why"] = "the product has no area-of-interest polygon (observed area unknown)"
            break
        else:
            row["why"] = "no delineation or grading product with a flood layer"
        out.append(row)
    return out


def kuro_aoi_labels(folder):
    out = []
    base = os.path.join(KURO, folder, "aoi")
    for aoi in sorted(os.listdir(base)):
        vers = sorted(os.listdir(os.path.join(base, aoi)))
        d = os.path.join(base, aoi, vers[0])

        def layer(k):
            fs = sorted(f for f in os.listdir(os.path.join(d, k)) if f.endswith(".shp")) if os.path.isdir(
                os.path.join(d, k)) else []
            return union(read(os.path.join(d, k, fs[0])).geometry) if fs else None
        row = {"aoi": int(aoi), "aoi_name": aoi, "product": f"Kuro Siwo {vers[0]}", "layout": "Kuro Siwo",
               "sources": [{"path": f"polygons/{folder}/aoi/{aoi}/{vers[0]}"}],
               "flood": layer("event"), "aoi_poly": layer("aoi"), "perm": layer("hydro")}
        if row["aoi_poly"] is None:
            row["why"] = "no AOI polygon"
        out.append(row)
    return out


# ── tiling ─────────────────────────────────────────────────────────────
def _raster(geom_u, x0, y1, n, sub):
    """Fraction of each of the n x n 30 m cells covered by geom_u (UTM), on a sub x sub grid per cell."""
    from affine import Affine
    from rasterio.features import rasterize
    from shapely import clip_by_rect
    if geom_u is None:
        return np.zeros((n, n), np.float32)
    f = P.CELL_M / sub
    g = clip_by_rect(geom_u, x0, y1 - n * P.CELL_M, x0 + n * P.CELL_M, y1)
    if g.is_empty:
        return np.zeros((n, n), np.float32)
    m = rasterize([(g, 1)], out_shape=(n * sub, n * sub), transform=Affine(f, 0, x0, 0, -f, y1), fill=0,
                  dtype="uint8", all_touched=False)
    return m.reshape(n, sub, n, sub).mean(axis=(1, 3)).astype(np.float32)


def tile_aoi(row, crs, earlier):
    """Label-only candidate boxes of one AOI: [(meta, flooded, observed, perm_label)]. `earlier`: AOI polygons (UTM)
    of earlier AOIs / sources of the same event; a box overlapping one is dropped (one label per place)."""
    import shapely
    from pyproj import Transformer
    from shapely.geometry import box
    from shapely.ops import transform
    tr = Transformer.from_crs(4326, crs, always_xy=True).transform
    a = transform(tr, row["aoi_poly"])
    fl = row["flood"]
    fl_u = transform(tr, fl) if fl is not None and not fl.is_empty else None
    pm_u = transform(tr, row["perm"]) if row.get("perm") is not None and not row["perm"].is_empty else None
    minx, miny, maxx, maxy = a.bounds
    S, n = P.BOX_SIDE_M, P.BOX_CELLS
    out, dropped = [], 0
    if fl_u is None:
        return out, dropped, a
    nx, ny = int(np.ceil((maxx - minx) / S)), int(np.ceil((maxy - miny) / S))
    ii, jj = np.meshgrid(np.arange(nx), np.arange(ny))
    ii, jj = ii.ravel(), jj.ravel()
    cells = shapely.box(minx + ii * S, miny + jj * S, minx + (ii + 1) * S, miny + (jj + 1) * S)
    shapely.prepare(a)
    shapely.prepare(fl_u)
    hit = shapely.intersects(a, cells) & shapely.intersects(fl_u, cells)
    ea = [e for e in earlier]
    for e in ea:
        shapely.prepare(e)
    for k in np.flatnonzero(hit):
        i, j = int(ii[k]), int(jj[k])
        x0, y0 = minx + i * S, miny + j * S
        b = cells[k]
        if any(shapely.intersects(e, b) and shapely.intersection(e, b).area > 0 for e in ea):
            dropped += 1
            continue
        obs = _raster(a, x0, y0 + S, n, P.SUB) >= P.COVER_MIN
        if obs.mean() < P.MIN_OBSERVED_LAND:
            continue
        fld = (_raster(fl_u, x0, y0 + S, n, P.SUB) >= P.COVER_MIN) & obs
        if int(fld.sum()) < P.MIN_FLOODED:
            continue
        pml = obs & (_raster(pm_u, x0, y0 + S, n, P.SUB) >= P.COVER_MIN) & ~fld
        nf, nd = int(fld.sum()), int((obs & ~fld & ~pml).sum())
        if nd < P.MIN_DRY:
            continue
        meta = {"aoi": row["aoi"], "i": i, "j": j, "crs": crs,
                "transform": [P.CELL_M, 0.0, x0, 0.0, -P.CELL_M, y0 + S], "shape": [n, n],
                "label_flooded": nf, "label_observed_dry": nd, "label_observed": float(obs.mean())}
        out.append((meta, fld, obs, pml))
    return out, dropped, a


def harvest_event(ev, prior_aois=()):
    """Every label-only candidate box of one event. prior_aois: lon/lat AOI polygons of earlier sources of the same
    activation (Kuro Siwo after EMS)."""
    rows = ems_aoi_labels(ev["code"]) if ev["source"] == "Copernicus EMS" else kuro_aoi_labels(ev["folder"])
    good = [r for r in rows if not r.get("why")]
    info = {"aois": [{k: r.get(k) for k in ("aoi", "aoi_name", "product", "layout", "sources", "why")} for r in rows]}
    if not good:
        return info | {"why": "no AOI with a usable label: " + "; ".join(sorted({r['why'] for r in rows})) if rows
                       else "no product"}, []
    from shapely.ops import unary_union
    c = unary_union([r["aoi_poly"] for r in good]).centroid
    crs = G.utm_crs(c.x, c.y)
    from pyproj import Transformer
    from shapely.ops import transform
    tr = Transformer.from_crs(4326, crs, always_xy=True).transform
    earlier = [transform(tr, p) for p in prior_aois]
    boxes, dropped = [], 0
    for r in good:
        bs, d, a = tile_aoi(r, crs, earlier)
        boxes += bs
        dropped += d
        earlier.append(a)
    info.update(crs=crs, aoi_union_wkt=unary_union([r["aoi_poly"] for r in good]).wkt, n_label_boxes=len(boxes),
                dropped_overlap=dropped)
    return info, boxes


def path(eid):
    return os.path.join(P.LABELS, f"{eid}.npz")


def save(eid, info, boxes):
    os.makedirs(P.LABELS, exist_ok=True)
    arr = {}
    metas = []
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


def wanted(e):
    return not e["reasons"] and (e.get("type") or e.get("rain_text"))


def run():
    from validation import guard
    cand = json.load(open(os.path.join(P.CACHE, "candidates.json")))
    log_p = os.path.join(P.CACHE, "labels_log.json")
    log = json.load(open(log_p)) if os.path.exists(log_p) else {}
    ems_aois = {}
    for e in cand["ems"] + cand["kuro_siwo"]:
        if not wanted(e):
            continue
        if e["id"] in log and (log[e["id"]].get("ok") or log[e["id"]].get("tries", 0) >= 2):
            if e["source"] == "Copernicus EMS" and os.path.exists(path(e["id"])):
                ems_aois[e["code"]] = load(e["id"])[0].get("aoi_union_wkt")
            continue
        guard.wait(e["id"])
        try:
            prior = []
            if e["source"] == "Kuro Siwo" and ems_aois.get(e["code"]):
                from shapely import wkt
                prior = [wkt.loads(ems_aois[e["code"]])]
            info, boxes = harvest_event(e, prior)
            save(e["id"], info, boxes)
            if e["source"] == "Copernicus EMS" and info.get("aoi_union_wkt"):
                ems_aois[e["code"]] = info["aoi_union_wkt"]
            log[e["id"]] = {"ok": True, "boxes": len(boxes), "why": info.get("why")}
        except Exception as ex:          # noqa: BLE001
            log[e["id"]] = {"ok": False, "error": f"{type(ex).__name__}: {str(ex)[:200]}",
                            "tries": log.get(e["id"], {}).get("tries", 0) + 1}
        json.dump(log, open(log_p + ".tmp", "w"), indent=1, sort_keys=True)
        os.replace(log_p + ".tmp", log_p)
        print(e["id"], e.get("type"), e.get("rain_text"), log[e["id"]], flush=True)


if __name__ == "__main__":
    from validation import guard
    guard.single_job()
    run()
