"""
v2's §3 features for one v2.1 event (FLOOD_V21_PLAN.md), on v1's scoring grid (GFD 20 km at 250 m; EMS 8 km at 30 m),
cached in ~/.cache/geowatch/validation_v21/features/<type>/<event>.npz. The copy of validation/v2/features.py with the
one change (feature 7 from GHSL, the epoch at or just before the event's year) and M8's type feature filled. A feature that could not be read is NaN and the cell is
unavailable; nothing is filled.

    python -m validation.v21.features <type> train|test
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys

import numpy as np

from validation import chips
from validation import inputs as I
from validation import protocol as P1
from validation.v2 import hydro
from validation.v21 import protocol as P

def fine_grid(g):
    """The ~30 m grid that nests in the scoring grid (250 m / 8 = 31.25 m; a 30 m grid is its own), plus the margin.
    Returns (window grid, factor, margin cells)."""
    a, _, x0, _, e, y1 = g["transform"]
    k = max(1, int(round(a / 30.0)))
    f = a / k
    m = int(round(P.WINDOW_MARGIN_M / f))
    H, W = g["shape"]
    return {"crs": g["crs"], "transform": [f, 0.0, x0 - m * f, 0.0, -f, y1 + m * f],
            "shape": [H * k + 2 * m, W * k + 2 * m]}, k, m


def blocks(a, k, m, H, W):
    """Cut the margin and view the box as (H, W, k*k) blocks."""
    b = a[m:m + H * k, m:m + W * k]
    return b.reshape(H, k, W, k).transpose(0, 2, 1, 3).reshape(H, W, k * k)


def agg(a, k, m, H, W, how):
    """Block aggregate over finite fine cells; a cell with fewer than half of them finite is missing."""
    b = blocks(a, k, m, H, W)
    ok = np.isfinite(b)
    enough = ok.mean(axis=2) >= 0.5
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            v = {"mean": np.nanmean, "min": np.nanmin, "max": np.nanmax}[how](b, axis=2) if how != "range" else \
                np.nanmax(b, axis=2) - np.nanmin(b, axis=2)
    return np.where(enough, v, np.nan)


def slope_deg(dem, cell_m):
    gy, gx = np.gradient(dem, cell_m)
    return np.degrees(np.arctan(np.hypot(gx, gy)))


# ── Earth Engine layers ────────────────────────────────────────────────
def ee_fine(win):
    import ee
    m = ee.Image(P1.MERIT)
    a = I.pixels(ee.Image.cat([I.fabdem().select(0).rename("dem"), m.select("upa").rename("upa")]).toFloat(),
                 win, "v2 fabdem+upa")
    return I.ranged(a["dem"], "elevation_m"), I.ranged(a["upa"], "upa_km2")


def _down(img, native_proj, g):
    import ee
    img = img.setDefaultProjection(native_proj)
    return img.reduceResolution(ee.Reducer.mean(), bestEffort=False, maxPixels=4096) if g["transform"][0] > 45 else img


def ee_cell(g, year):
    """Scoring-grid layers: distance to a MERIT channel, past water, clay, built-up share (GHSL). One call per layer
    so a failure names its layer."""
    import ee
    out = {}
    m = ee.Image(P1.MERIT)
    mp = m.projection()
    ch = m.select("upa").gte(P.CHANNEL_KM2).unmask(0)
    dist = ch.fastDistanceTransform(256, "pixels", "squared_euclidean").sqrt() \
        .multiply(ee.Image.pixelArea().sqrt()).reproject(mp)
    out["chan_dist_m"] = I.pixels(_down(dist.rename("v"), mp, g).toFloat(), g, "v2 channel distance")["v"]

    last = min(year - 1, P.JRC_LAST_YEAR)
    jc = ee.ImageCollection(P.JRC_MONTHLY).filterDate(f"{P.JRC_FIRST_YEAR}-01-01", f"{last + 1}-01-01").select("water")
    jp = ee.Image(ee.ImageCollection(P.JRC_MONTHLY).first()).projection()
    w = jc.map(lambda i: i.unmask(0))
    seen = w.map(lambda i: i.gt(0)).sum()
    wet = w.map(lambda i: i.eq(2)).sum()
    frac = wet.divide(seen).updateMask(seen.gte(P.JRC_MIN_MONTHS))
    out["past_water"] = I.pixels(_down(frac.rename("v"), jp, g).toFloat(), g, "v2 past water")["v"]

    s = ee.Image(P.SOILGRIDS_CLAY)
    clay = ee.Image.cat([s.select(b).multiply(wt) for b, wt in zip(P.CLAY_BANDS, P.CLAY_WEIGHTS)]) \
        .reduce(ee.Reducer.sum()).divide(sum(P.CLAY_WEIGHTS) * 10.0)
    out["clay"] = I.pixels(clay.rename("v").toFloat(), g, "v2 clay")["v"]

    # v2.1: built-up share from GHSL GHS-BUILT-S, the epoch at or just before the event's year (FLOOD_V21_PLAN.md)
    ep = P.ghsl_epoch(year)
    if ep is None:
        out["built"] = np.full(tuple(g["shape"]), np.nan)
    else:
        gh = ee.Image(f"{P.GHSL}/{ep}").select("built_surface")
        gp = gh.projection()
        share = gh.divide(P.GHSL_CELL_M2)
        out["built"] = I.pixels(_down(share.rename("v"), gp, g).toFloat(), g, "v21 ghsl built")["v"]
    for k, (lo, hi) in {"chan_dist_m": (0, 1e6), "past_water": (0, 1), "clay": (0, 100), "built": (0, 1)}.items():
        v = out[k]
        with np.errstate(invalid="ignore"):
            out[k] = np.where(np.isfinite(v) & (v >= lo) & (v <= hi), v, np.nan)
    return out


# ── one event ──────────────────────────────────────────────────────────
def compute_grid(ty, g, year, upa_km2, swe_loss_m=None):
    """Every §3 feature of type `ty` on scoring grid g. year: the event year (built-up epoch; past water up to the
    year before). upa_km2: MERIT upstream area on g (v1's terrain layer). swe_loss_m (M8 only): ERA5-Land snow water
    equivalent lost over the upstream basin in the 14 days before the event, on g (v1's snowmelt input,
    validation.inputs.swe_loss_upstream); missing = NaN."""
    from validation.methods.common import log_area
    H, W = g["shape"]
    win, k, m = fine_grid(g)
    cell = win["transform"][0]
    dem, upa = ee_fine(win)
    hand, _ = hydro.hand(dem, upa, cell, P.CHANNEL_KM2)
    sl = slope_deg(dem, cell)
    f = {"hand_min": agg(hand, k, m, H, W, "min"), "hand_mean": agg(hand, k, m, H, W, "mean"),
         "slope_mean": agg(sl, k, m, H, W, "mean"), "relief_m": agg(dem, k, m, H, W, "range"),
         "log_upa": log_area(upa_km2)}
    f.update(ee_cell(g, int(year)))
    if ty == "flash_flood":
        f["stream_power"] = f["log_upa"] * f["slope_mean"]
    if ty == "snowmelt":
        f["swe_loss_m"] = np.full((H, W), np.nan) if swe_loss_m is None else np.asarray(swe_loss_m, np.float64)
    return f


def compute(ty, rec, lab, chip):
    return compute_grid(ty, lab["grid"], int(rec["date"][0][:4]), chip["upa_km2"], chip.get("swe_loss_m"))


def path(ty, eid):
    return os.path.join(P.FEAT_DIR, ty, f"{eid}.npz")


def load_event(ty, rec):
    """(label, v1 chip, v1 usable mask) of one record, checked against the manifest's hashes."""
    from validation import methods  # noqa: F401
    import importlib
    e = {"id": rec["id"], "source": rec["source"], "began": rec["date"][0], "ended": rec["date"][1]}
    lab, why = chips.label(e)
    if lab is None or lab["sha256"] != rec["label_sha256"]:
        raise RuntimeError(f"{rec['id']}: label differs from the manifest ({why})")
    c = chips.chip(ty, e, lab)
    if rec.get("chip_sha256") and chips.chip_sha(c) != rec["chip_sha256"]:
        raise RuntimeError(f"{rec['id']}: v1 inputs differ from the manifest")
    ok, why = chips.usable(ty, c, lab, importlib.import_module(f"validation.methods.{ty}"))
    if ok is None:
        raise RuntimeError(f"{rec['id']}: {why}")
    return lab, c, ok


def build(ty, rec):
    p = path(ty, rec["id"])
    if os.path.exists(p):
        return p
    lab, c, _ = load_event(ty, rec)
    f = compute(ty, rec, lab, c)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    np.savez_compressed(p + ".tmp.npz", **{k: np.asarray(v, np.float32) for k, v in f.items()})
    os.replace(p + ".tmp.npz", p)
    return p


def table(ty, rec):
    """(X cells x features, y, elevation, usable mask, shape) of one event: v1 usable cells with every v2 feature."""
    lab, c, ok = load_event(ty, rec)
    z = np.load(path(ty, rec["id"]))
    names = P.features(ty)
    X = np.stack([z[n].astype(np.float64) for n in names], -1)
    use = ok & np.isfinite(X).all(-1) & (lab["flooded"] | lab["dry"])
    return {"X": X, "use": use, "flooded": lab["flooded"], "dry": lab["dry"],
            "elevation_m": np.asarray(c["elevation_m"], np.float64), "names": names}


def file_sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def run(ty, split):
    from validation import guard
    man = json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json")))
    if man.get("stop"):
        print(ty, "stops:", man["stop"])
        return
    recs = [r for r in man["records"] if r["status"] == split]
    if split == "test":
        from validation.v21 import evaluate as E
        E.check_tag()
    log = os.path.join(P.CACHE, f"features_{ty}_{split}.json")
    done = json.load(open(log)) if os.path.exists(log) else {}
    for r in recs:
        if r["id"] in done and (done[r["id"]].get("ok") or done[r["id"]].get("tries", 0) >= 2):
            continue                 # built, or failed twice (rule 2: one unchanged retry) -> unavailable
        guard.wait(r["id"])
        t0 = dt.datetime.now()
        try:
            p = build(ty, r)
            done[r["id"]] = {"ok": True, "sha256": file_sha(p), "s": (dt.datetime.now() - t0).seconds}
        except Exception as ex:      # noqa: BLE001
            done[r["id"]] = {"ok": False, "error": f"{type(ex).__name__}: {str(ex)[:200]}",
                             "tries": done.get(r["id"], {}).get("tries", 0) + 1}
        json.dump(done, open(log, "w"), indent=1, sort_keys=True)
        print(r["id"], done[r["id"]], flush=True)


if __name__ == "__main__":
    from validation import guard
    P.no_battery_pause()
    guard.single_job()
    os.makedirs(P.CACHE, exist_ok=True)
    guard.ee_init()
    run(sys.argv[1], sys.argv[2])
