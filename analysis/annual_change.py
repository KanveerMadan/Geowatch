"""Area comparison on the joint observed support of two annual 10 m grids."""
import base64
import io
import json
import os
import tempfile
import threading
from pathlib import Path

import numpy as np
from PIL import Image

from analysis import annual_pixels as pixels
from analysis.contract import sha256_json

KEYS = ["water", "trees", "built", "crops", "bare", "other", "snow", "wetland"]
LABELS = ["Water", "Trees", "Built-up area", "Farmland", "Bare ground / construction",
          "Other land", "Snow / ice", "Wetland"]
VERSION = "annual-1"
_slot = threading.Lock()


class Busy(Exception):
    pass


def land_state(a):
    p = np.stack([a["water"], a["trees"], a["built"], a["crops"], a["bare"],
                  a["grass"] + a["shrub_and_scrub"], a["snow_and_ice"], a["flooded_vegetation"]])
    winners = p.argmax(axis=0)
    crop = (a["crop_days"] >= .25) & np.isin(winners, [4, 5])
    winners[crop] = 3
    ranked = np.sort(p, axis=0)
    margin = ranked[-1] - ranked[-2]
    # A seasonal crop override needs repeated crop observations for a clear transition.
    margin[crop] = np.minimum(a["crop_days"][crop] - .25, .19)
    return p, winners, margin


def row(key, label, unit, values, widths, level, reason):
    available = all(v is not None for v in values)
    delta = float(values[1] - values[0]) if available else None
    spread = float(sum(widths)) if available else None
    return dict(key=key, label=label, unit=unit, values=values, widths=widths, delta=delta,
                percent=100 * delta / abs(values[0]) if available and values[0] else None,
                spread=spread, clear=available and abs(delta) > spread,
                confidence=level if available else "Low", reason=reason)


def reliability(counts, years, base, reason, share):
    few = [str(y) for y, count in zip(years, counts) if count < 6]
    if few:
        return "Low", "Few clear images in " + " and ".join(few) + "."
    if share < .8:
        return "Low", "Only part of the area was observed in both years."
    return base, reason


def picture(a):
    rgb = np.stack([a[k] for k in ["red", "green", "blue"]], axis=-1)
    valid = np.isfinite(rgb).all(axis=-1)
    if not valid.any():
        return None
    rgb = (np.clip(np.nan_to_num(rgb) / .3, 0, 1) ** (1 / 1.3) * 255).astype("uint8")
    buf = io.BytesIO()
    Image.fromarray(np.dstack([rgb, valid.astype("uint8") * 255])).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def summarize(a, b, m2, years, as_of):
    area = m2.astype("float64") / 1e6
    total = float(area.sum())
    ps, labels, margins = zip(*(land_state(x) for x in (a, b)))
    valid = np.isfinite(ps[0]).all(axis=0) & np.isfinite(ps[1]).all(axis=0)
    valid &= (a["dw_n"] > 0) & (b["dw_n"] > 0)
    measured = float(area[valid].sum())
    counts = [int(np.median(x["dw_n"][valid])) if valid.any() else 0 for x in (a, b)]
    support = np.minimum(a["dw_n"], b["dw_n"])
    margin = np.minimum(*margins)
    conf = np.where((support >= 8) & (margin >= .2), 3,
                    np.where((support >= 3) & (margin >= .08), 2, 1))
    conf[~valid] = 0
    rows = []
    for i, (key, label) in enumerate(zip(KEYS, LABELS)):
        values = [float(area[valid & (l == i)].sum()) for l in labels]
        if measured and key in ("snow", "wetland") and not any(values):
            continue
        widths = [abs(float((p[i][valid] * area[valid]).sum()) - v) for p, v in zip(ps, values)]
        seasonal = key in ("crops", "bare", "wetland", "other")
        level, reason = reliability(counts, years, "Medium" if seasonal else "High",
                                    "Seasonal cover can look different between visits." if seasonal else
                                    "Annual cover is averaged across clear observations.", measured / total)
        if level == "High" and any(w > max(v * .35, measured * .01) for v, w in zip(values, widths)):
            level, reason = "Medium", "The two ways of estimating this cover disagree."
        r = row(key, label, "km²", values if measured else [None]*2, widths if measured else [None]*2,
                level, reason if measured else "No shared clear land-cover observations.")
        r["shares"] = [100 * v / measured for v in values] if measured else [None]*2
        rows.append(r)

    nd = [x["ndvi"] for x in (a, b)]
    clear_nd = np.isfinite(nd[0]) & np.isfinite(nd[1])
    nd_err = [np.sqrt(np.maximum(0, x["ndvi2"] - x["ndvi"]**2) / np.maximum(x["ndvi_n"], 1)) for x in (a, b)]
    def avg(v, mask):
        return float(np.average(v[mask], weights=area[mask])) if mask.any() else None
    # In 2016 only the later endpoint has surface reflectance.
    masks = [clear_nd if clear_nd.any() else np.isfinite(v) for v in nd]
    ns = [int(np.nanmedian(x["ndvi_n"][mask])) if mask.any() else 0 for x, mask in zip((a, b), masks)]
    level, reason = reliability(ns, years, "High", "Cloud-masked Sentinel-2 surface reflectance.",
                                area[clear_nd].sum() / total)
    r = row("ndvi", "Greenness", "NDVI", [avg(v, m) for v, m in zip(nd, masks)],
            [avg(v, m) for v, m in zip(nd_err, masks)], level, reason)
    if not clear_nd.any():
        r.update(delta=None, spread=None, percent=None, clear=False, confidence="Low",
                 reason="Greenness starts in 2017." if years[0] == 2016 else "No shared clear observations.")
    rows.append(r)
    nd_delta = nd[1] - nd[0]
    nd_code = np.where(np.abs(nd_delta) > nd_err[0] + nd_err[1],
                       np.clip(np.nan_to_num(nd_delta) * 125, -125, 125).round() + 127, 127)
    nd_code[~clear_nd] = 255

    byears = [min(y, 2023) for y in years]
    bv = [np.isfinite(x["foot"]) & np.isfinite(x["density"]) for x in (a, b)]
    common = bv[0] & bv[1]
    bm = [common if common.any() else m for m in bv]
    for key, label, unit in [("buildings", "Building count", "buildings"), ("foot", "Building footprint area", "km²")]:
        vals, widths = [], []
        for x, mask in zip((a, b), bm):
            if not mask.any():
                vals.append(None)
                widths.append(None)
                continue
            def summed(band):
                weights = m2 if key == "buildings" else area
                return float(np.sum(x[band][mask] * weights[mask], dtype="float64"))
            value = summed("density" if key == "buildings" else "foot")
            widths.append(abs(value - summed("density_lo")) if key == "buildings" else
                          max(value - summed("foot_lo"), summed("foot_hi") - value))
            vals.append(value)
        cover = float(area[common].sum() / total)
        reason = "Satellite-derived footprints through 2023."
        if cover < .8:
            reason = "Only part of the area has building observations." if common.any() else "Not available for this area"
        r = row(key, label, unit, vals, widths, "Medium" if cover >= .8 else "Low", reason)
        if not common.any() or byears[0] == byears[1]:
            r.update(clear=False, delta=None, percent=None, spread=None)
            if common.any():
                r["reason"] = "Both dates use the same 2023 survey."
        rows.append(r)
    gain = common & (a["foot_hi"] < .25) & (b["foot_lo"] >= .5)
    loss = common & (b["foot_hi"] < .25) & (a["foot_lo"] >= .5)
    building_code = np.where(common, gain.astype(int) + 2 * loss.astype(int), 255)

    changed = (conf >= 2) & (labels[0] != labels[1])
    code = labels[0] * 8 + labels[1]
    amounts = np.bincount(code[changed], weights=area[changed], minlength=64)
    top = [dict(before=LABELS[i//8], after=LABELS[i%8], area=float(amounts[i]))
           for i in np.argsort(-amounts, kind="stable")[:5] if amounts[i] > 0]
    raw = np.stack([code, conf, nd_code, building_code], axis=-1).astype("uint8")
    clear = sorted([r for r in rows if r["key"] in KEYS and r["clear"]], key=lambda r: -abs(r["delta"]))
    def phrase(r):
        change = f'{abs(r["percent"]):.0f}%' if r["percent"] is not None else f'{abs(r["delta"]):.3f} km²'
        return f'{r["label"]} {"increased" if r["delta"] > 0 else "decreased"} by {change}'
    headline = ", ".join(phrase(r) for r in clear[:2]) + "." if clear else (
        "No clear change in total land-cover areas." if measured else "Too few shared observations to compare land cover.")
    return dict(years=list(years), periods=[pixels.period(y, as_of) for y in years], building_years=byears,
                rows=rows, headline=headline, top=top, measured_km2=measured, total_km2=total,
                observations=counts, width=raw.shape[1], height=raw.shape[0],
                cells=base64.b64encode(raw.tobytes()).decode(), pictures=[picture(a), picture(b)])


def comparison(bbox, years, as_of, version_id, root, admit=None, executor=None):
    from analysis import store
    if not 2016 <= years[0] < years[1] <= as_of.year:
        raise ValueError("Choose two different years in the available range.")
    dates = [pixels.period(y, as_of) for y in years]
    key = sha256_json([VERSION, version_id, [round(v, store.BBOX_DECIMALS) for v in bbox], years, dates])
    path = Path(root) / "_annual" / (key + ".json")
    if path.is_file():
        return json.loads(path.read_bytes())
    if executor is not None:
        # Reuse the analysis worker pool on a cold custom pair. Cancel a queued
        # request promptly if a job occupies the worker; a cache hit never queues.
        from concurrent.futures import TimeoutError
        pending = executor.submit(comparison, bbox, years, as_of, version_id, root, admit)
        try:
            return pending.result(timeout=.2)
        except TimeoutError:
            if pending.cancel():
                raise Busy("The analysis worker is occupied.")
            return pending.result()
    with store._lock("annual-" + key):
        if path.is_file():
            return json.loads(path.read_bytes())
        if not _slot.acquire(blocking=admit is None):
            raise Busy("Another comparison is running.")
        try:
            if admit:
                admit()
            data = summarize(*pixels.fetch(bbox, years, as_of), years, as_of)
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                tmp = f.name
                try:
                    f.write(json.dumps(data, separators=(",", ":"), allow_nan=False).encode())
                    f.flush()
                    os.replace(tmp, path)
                finally:
                    Path(tmp).unlink(missing_ok=True)
            return data
        finally:
            _slot.release()
