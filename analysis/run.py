"""
The end-to-end analysis run. No 7-class classifier anywhere:

    AOI -> vector layer (item 19) -> OSM coverage (item 20)
        -> fractions (a swappable producer; analysis/fractions.py)
        -> flood susceptibility (item 26's five modules)
        -> change (item 25) -> aggregation (item 22, plus wards)
        -> result (analysis/contract.py)

Every Earth Engine or Overpass call runs in a stage with an explicit
timeout (analysis/stages.py). A stage that times out or fails is recorded
in `stages` and every output that depended on it says so; the run goes on.

`deps` replaces the external fetches, so the whole chain runs offline in
tests on a synthetic layer.
"""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone

import numpy as np

from analysis import contract as C
from analysis import hazards as H
from analysis.stages import STAGE_TIMEOUT_S, run_stage, summary

SCHEMA = "geowatch.analysis/1"
PIPELINE = "fraction_vector"

# Fixed 2026-10-28, before any real-data run of this pipeline.
DEFAULT_WINDOW_DAYS = 90           # when no dates are given: the 90 days ending yesterday
CHANGE_BASELINE_YEARS_BACK = 5     # change compares the window with the same window 5 years earlier
OB_TEMPORAL_YEARS = (2016, 2023)   # Open Buildings 2.5D Temporal's years (vector/change.py)


# ── windows ─────────────────────────────────────────────────────────────

def resolve_window(start: str | None, end: str | None, today: date | None = None) -> dict:
    """Explicit dates are kept; missing ones become the DEFAULT_WINDOW_DAYS
    ending yesterday. Resolved BEFORE caching, so the cache key is a date."""
    if bool(start) != bool(end):
        raise ValueError("give both start and end dates, or neither")
    if start:
        s, e = date.fromisoformat(start), date.fromisoformat(end)
        if s >= e:
            raise ValueError("start must be before end")
        return {"start": s.isoformat(), "end": e.isoformat(), "mode": "manual"}
    today = today or date.today()
    e = today - timedelta(days=1)
    return {"start": (e - timedelta(days=DEFAULT_WINDOW_DAYS)).isoformat(),
            "end": e.isoformat(), "mode": "latest_auto"}


def _years_back(d: date, n: int) -> date:
    try:
        return d.replace(year=d.year - n)
    except ValueError:                        # 29 February
        return d.replace(year=d.year - n, day=28)


def change_epochs(window: dict) -> dict:
    """vector.change EPOCHS for this window: S2 epochs are the window and the
    same calendar window CHANGE_BASELINE_YEARS_BACK earlier; built epochs are
    those years clamped to Open Buildings Temporal's, or None if they collapse."""
    s, e = date.fromisoformat(window["start"]), date.fromisoformat(window["end"])
    bs, be = _years_back(s, CHANGE_BASELINE_YEARS_BACK), _years_back(e, CHANGE_BASELINE_YEARS_BACK)
    lo, hi = OB_TEMPORAL_YEARS
    ya, yb = min(max(bs.year, lo), hi), min(max(e.year, lo), hi)
    built = (ya, yb) if ya < yb else None
    return {"s2": ((bs.isoformat(), be.isoformat()), (s.isoformat(), e.isoformat())),
            "built": built, "built_noise": (yb - 1, yb) if built else None}


# ── default external dependencies ───────────────────────────────────────

def _default_deps():
    from analysis.annual_change import comparison

    def init_ee():
        from ingestion.gee_client import initialize_gee
        initialize_gee()

    def load_layer(name, bbox):
        from vector.roads import load_road_layer
        return load_road_layer(name, bbox)

    def fetch_dem(layer, transform, shape):
        from susceptibility.terrain import fetch_dem as f
        return f(layer, transform, shape)

    def fetch_waterways(name, bbox):
        from analysis.waterways import fetch_waterways as f
        return f(name, bbox)

    def run_change(layer, epochs):
        from analysis.change_history import run_history
        return run_history(layer, epochs)

    def fetch_hydro_rasters(bbox, transform, shape, crs, ref_year):
        from susceptibility.hydro_rasters import fetch_hydro_rasters as f
        return f(bbox, transform, shape, crs, ref_year)

    def fetch_cause_counts(layer, transform, shape, window, cloud_cover_threshold):
        from analysis.observability import fetch_cause_counts as f
        return f(layer, transform, shape, window, cloud_cover_threshold)

    return {"annual_comparison": comparison, "init_ee": init_ee, "load_layer": load_layer, "context_fns": None,
            "fetch_dem": fetch_dem, "fetch_waterways": fetch_waterways,
            "run_change": run_change, "fetch_cause_counts": fetch_cause_counts,
            "fetch_hydro_rasters": fetch_hydro_rasters}


# ── output builders ─────────────────────────────────────────────────────

def _aoi_fraction_outputs(layer, fset: dict, mv: dict) -> dict:
    """AOI-level value per fraction: one-unit aggregation over the AOI."""
    from vector.units import aggregate
    agg = aggregate([layer.aoi], fset, {}, fractions=fset["fractions"],
                    not_computed=tuple(fset["not_computed"]))["units"][0]
    out = {}
    for f in fset["fractions"]:
        cell = agg[f]
        cov = C.coverage(cell["coverage"], "share of the AOI's area observed for this fraction")
        extra = {"method": fset["method"].get(f), "producer": fset["producer"].get(f),
                 "unit": "area fraction in [0, 1]"}
        if cell["value"] is None or cell["status"] != "available":
            out[f] = C.output(None, status="insufficient_observation",
                              validation_status=fset["labels"][f], coverage=cov,
                              data_sources=fset["sources"][f], model_version=mv, **extra)
        else:
            out[f] = C.output(round(float(cell["value"]), 6), validation_status=fset["labels"][f],
                              coverage=cov, data_sources=fset["sources"][f], model_version=mv,
                              **extra)
    for f, why in fset["not_computed"].items():
        out[f] = C.absent("not_computed", reason=why, validation_status=fset["labels"][f],
                          data_sources=fset["sources"][f], model_version=mv)
    return out


def derive_osm_claims(layer, modules: dict) -> dict:
    """Item 39 (C15): every OSM claim the result makes, derived after the
    layer and the flood modules have run, from what they actually did."""
    fs = layer.fetch_status("all")
    retrieved = [g for g, n in (layer.fetch.get("clauses") or {}).items() if n is not None]
    pluvial_inputs = modules["pluvial"].get("inputs") or {}
    return {
        "osm_available": bool(layer.ways) and (bool(retrieved) or not layer.fetch.get("clauses")),
        "highway_ways": len(layer.ways),
        "highway_fetch": fs,
        # flood round 4: road space is part of pluvial's impervious share
        "road_conduits_used_by_pluvial": "conduits" in pluvial_inputs,
        "claims_derived_from": "outcome (layer as built, pluvial inputs used)",
    }


def _coverage_output(cov: dict, mv: dict, claims: dict | None = None) -> dict:
    return C.output(cov["osm_density_percentile"], validation_status=cov["validation_status"],
                    coverage=C.coverage(1.0, "AOI-level score over every retrieved OSM clause",
                                        fetch=cov["road_length_fetch"]["all"]),
                    data_sources=["OpenStreetMap highway=* (Overpass)",
                                  f"footprints: {cov['footprint_source']}"],
                    model_version=mv, unit="percentile of narrow pedestrian density",
                    coverage_regime_flag=cov["coverage_regime_flag"],
                    low_coverage_warning=cov["low_coverage_warning"], scored=cov["scored"],
                    regime_reasons=cov["regime_reasons"],
                    topology_metrics_suppressed=cov["topology_metrics_suppressed"],
                    footprint_metrics_confidence=cov["footprint_metrics_confidence"],
                    narrow_pedestrian_km_per_km2=cov["narrow_pedestrian_km_per_km2"],
                    percentile_basis=cov["percentile_basis"],
                    reference_set_size=cov["reference_set_size"],
                    reference_measured_on=cov["reference_measured_on"],
                    measure=cov["measure"], source_layer_id=cov["source_layer_id"],
                    **({"osm_claims": claims} if claims else {}))


def _change_outputs(ch: dict | None, stage: dict, epochs: dict, fset: dict, mv: dict) -> dict:
    from analysis.change_history import SCHEMA as HISTORY_SCHEMA
    from vector.change_observations import SOURCES
    if ch is None or ch.get("schema") == HISTORY_SCHEMA:
        summary = ch["summary"] if ch is not None else {
            "schema": HISTORY_SCHEMA, "period": epochs["s2"][1],
            "training_period": [epochs["s2"][0][0], epochs["s2"][1][0]],
            "counts": {}, "alerts_enabled": False}
        areas = summary.get("support_area_m2", {})
        total = sum(areas.values())
        supported = total - areas.get("insufficient_observation", 0)
        sources = [SOURCES[s["source"]]["asset"] for s in summary.get("source_status", [])
                   if s["source"] in SOURCES and s["status"] in ("partial", "available")]
        sources.extend(s["source"] for s in summary.get("survey_sources", []))
        status = ("available" if supported > 0 or summary.get("survey_measurements") else
                  "insufficient_observation" if ch is not None else stage["status"])
        return {"history": C.output(summary if status == "available" else None, status=status,
                validation_status="experimental", data_sources=sources or ["change observation history"],
                coverage=C.coverage(supported / total if total else 0.0,
                                    "share of reporting-cell area with a usable monitored signal"),
                model_version=mv, summary=summary,
                reason=None if status == "available" else stage.get("error") or "Insufficient comparable observations")}
    out = {}
    sources = {"built": ["GOOGLE/Research/open-buildings-temporal/v1 building_presence"],
               "vegetation": fset["sources"].get("vegetation", ["none"]),
               "water": fset["sources"].get("water", ["none"])}
    for f in ("built", "vegetation", "water"):
        label = fset["labels"].get(f, "placeholder")
        r = (ch or {}).get("fractions", {}).get(f)
        if r is None:
            if stage["status"] != "ok":
                status, why = stage["status"], f"change stage {stage['status']}: {stage.get('error')}"
            else:
                status, why = "not_computed", "no Open Buildings Temporal epoch pair for this window"
            out[f] = C.absent(status, reason=why, validation_status=label,
                              data_sources=sources[f], model_version=mv)
            continue
        counts = r["counts"]
        n = sum(counts.values())
        judged = counts["increase"] + counts["decrease"] + counts["no_detectable_change"]
        out[f] = C.output(
            {k: counts[k] for k in ("increase", "decrease", "no_detectable_change")},
            validation_status=C.worst(label, r.get("validation_status", label)),
            coverage=C.coverage(judged / n if n else 0.0,
                                "share of change-grid units observed well enough in both epochs"),
            data_sources=sources[f], model_version=mv,
            unit="count of 100 m grid units", counts_all=counts, noise=r["noise"], k=r["k"],
            threshold=r["threshold"], noise_basis=r.get("noise_basis"), method=r.get("method"),
            epochs=r.get("epochs"))
    for f, why in fset["not_computed"].items():
        out[f] = C.absent("not_computed", reason=why, validation_status="placeholder",
                          data_sources=["none: not computed"], model_version=mv)
    return out


def _aggregation_outputs(unit_sets: dict, mv: dict, fset: dict) -> dict:
    out = {}
    for t, b in unit_sets.items():
        extra = {"unit_type": t, "consistency": (b.get("consistency") or {}).get("result"),
                 "fetch": b.get("fetch")}
        label = "experimental"
        sources = ["item 19 vector layer"] + ([f"boundary layer {t.split(':', 1)[1]}"]
                                             if t.startswith("ward:") else [])
        key = t.replace(":", "__")     # ward:<id> -> ward__<id>
        if not b["units"]:
            out[key] = C.absent("unavailable", reason=b.get("reason", "no units"),
                              validation_status=label, data_sources=sources, model_version=mv,
                              **extra)
            continue
        covs = [u["vegetation"]["coverage"] if "vegetation" in u else 0.0 for u in b["units"]]
        out[key] = C.output(
            b["n_units"], validation_status=label,
            coverage=C.coverage(float(np.mean(covs)), "mean per-unit observed share (vegetation)"),
            data_sources=sources, model_version=mv, unit="number of units", **extra)
    return out


def version_for(producer, commit: dict | None = None) -> dict:
    """model_version for a run with `producer`. Computable before running,
    so the cache can be checked first (analysis/store.py)."""
    from analysis.change_semantics import external_versions
    return C.model_version({"fraction_producer": producer.artifact()["sha256"],
                            "change_history": C.sha256_json(external_versions()),
                            "flood_validation_result": C.FLOOD_VALIDATION_SHA256,
                            "flood_validation_round2_result": C.FLOOD_VALIDATION_ROUND2_SHA256},
                           commit=commit)


# ── the run ─────────────────────────────────────────────────────────────

def run_analysis(bbox, window: dict, *, name: str, producer=None, boundary_id: str | None = None,
                 verdicts: dict | None = None, deps: dict | None = None,
                 commit: dict | None = None, progress=None, results_root=None) -> tuple:
    """Run the whole chain. Returns (result, unit_sets).

    `progress(event)`, if given, is told as the run goes: {"stage", "status":
    "running"} before a stage, the stage's summary after it, and {"outputs":
    {group: ...}} as each output group is final (analysis/jobs.py streams
    these). It never changes what is computed."""
    from rasterio.transform import Affine
    from analysis.fractions import StandInFractions
    from analysis.waterways import distance_map
    from configs.pluvial_constants import HYDROLOGY_PIXEL_M
    from vector.coverage import score_layer
    from vector.fractions import PIXEL_M, grid_for
    from susceptibility.inputs import road_conduits, surface
    from susceptibility.terrain import FABDEM_ASSET, terrain_surfaces

    t0 = time.time()
    producer = producer or StandInFractions()
    # Injected providers keep offline analyses independent of live Earth Engine.
    defaults = _default_deps()
    annual_provider = (defaults if deps is None else deps).get("annual_comparison")
    deps = {**defaults, **(deps or {})}
    verdicts = C.flood_verdicts() if verdicts is None else verdicts
    art = producer.artifact()
    mv = version_for(producer, commit)
    stages = {}
    emit = progress or (lambda event: None)

    def stage(key, fn, *a, timeout_key=None):
        emit({"stage": key, "status": "running"})
        o = run_stage(key, fn, *a, timeout_s=STAGE_TIMEOUT_S[timeout_key or key],
                      heartbeat=lambda: emit({"stage": key, "status": "running", "heartbeat": True}))
        stages[key] = summary(o)
        emit(stages[key])
        return o

    ee = stage("ee_init", deps["init_ee"], timeout_key="context")
    if ee["status"] != "ok":
        raise RuntimeError(f"satellite archive {ee['status']}: {ee.get('error')}")

    # 1. item 19: the vector layer. Everything downstream reads it.
    lo = stage("road_layer", deps["load_layer"], name, tuple(bbox))
    if lo["status"] != "ok":
        raise RuntimeError(f"road layer {lo['status']}: {lo.get('error')}")
    layer = lo["value"]

    # 2. item 20: coverage, derived from the layer as built.
    cov = score_layer(layer)

    # 3. fractions on a 10 m grid nested in the 30 m hydrology grid.
    k = int(round(HYDROLOGY_PIXEL_M / PIXEL_M))
    ht, (H_, W_) = grid_for(layer, HYDROLOGY_PIXEL_M)
    ft, fshape = ht * Affine.scale(1.0 / k), (H_ * k, W_ * k)
    fo = stage("s2_composite", producer.produce, layer, ft, fshape, window)
    if fo["status"] != "ok":
        raise RuntimeError(f"fraction producer {fo['status']}: {fo.get('error')}")
    fset = fo["value"]
    emit({"outputs": {"fractions": _aoi_fraction_outputs(layer, fset, mv)}})

    # 3b. item 33: observability (the denominator) and estimate quality.
    from analysis import observability as OB
    oo = stage("observability", deps["fetch_cause_counts"], layer, ft, fshape, window,
               producer.CLOUD_COVER_THRESHOLD)
    obs_out, eq_out = OB.outputs(fset["valid_obs"], OB.aoi_mask(layer, ft, fshape), oo, fset,
                                 window, mv)
    emit({"outputs": {"observability": obs_out, "estimate_quality": eq_out}})

    # 4. flood surfaces and context.
    surfaces = dict(producer.hydrology_inputs(layer, fset, ht, (H_, W_), k))
    if len(layer.fetch.get("unavailable", [])) < len(layer.fetch.get("clauses", {})) \
            or not layer.fetch.get("clauses"):
        # Item 34: with every highway clause unretrieved there is no road
        # evidence; zero conduit area would read as "no roads".
        surfaces["conduits"] = road_conduits(layer, ht, (H_, W_))
    do = stage("dem", deps["fetch_dem"], layer, ht, (H_, W_))
    if do["status"] == "ok":
        surfaces["terrain"] = terrain_surfaces(do["value"], HYDROLOGY_PIXEL_M)
        # flood round 4: pluvial routes water on the elevation itself
        surfaces["dem"] = surface(do["value"], FABDEM_ASSET, "bilinear, hydrology grid",
                                  "experimental")
    wo = stage("waterways", deps["fetch_waterways"], name, tuple(bbox))
    waterway = None
    if wo["status"] == "ok":
        waterway = distance_map(wo["value"]["ways"], layer.crs, ht, (H_, W_))
        stages["waterways"]["unavailable_clauses"] = wo["value"]["unavailable"]
    ctx, cstages = H.fetch_context(tuple(bbox), fns=deps["context_fns"])
    stages.update(cstages)
    for st in cstages.values():
        emit(st)
    # Item 26 Phase 1a: fluvial, flash flood and waterlogging read per-pixel
    # rasters on the hydrology grid. A stage that did not finish becomes their
    # input's status (item 38), never an "available" context.
    ro = stage("hydro_rasters", deps["fetch_hydro_rasters"], tuple(bbox), ht, (H_, W_),
               layer.crs.to_string(), int(window["end"][:4]))
    rasters = ro["value"] if ro["status"] == "ok" else None
    ctx["hydro_rasters"] = ({"status": "available", "errors": rasters.get("errors", {})}
                            if rasters else H.context_from_outcome(ro))
    app = H.applicability_for(ctx, surfaces.get("impervious"))
    modules = H.run_modules(ctx, surfaces, waterway, app, rasters)
    hz = H.hazard_outputs(modules, mv, verdicts, has_waterways=waterway is not None,
                          ctx=ctx, stage_status=stages)
    # Item 37: every per-pixel flood map, rendered with no-data as its own
    # state (Phase 4 Step B: all of them, not only pluvial). A module whose
    # score was withheld keeps its map out of the output, as pluvial did.
    from analysis.rasters import map_record
    maps, map_meta, hazard_10m = {}, {}, {}
    for h in H.HAZARDS:
        smap = modules[h].get("susceptibility_map")
        if smap is None:
            continue
        map_name = f"{h}_susceptibility"
        meta, png = map_record(map_name, smap, ht, layer.crs.to_string())
        maps[map_name], map_meta[map_name] = png, meta
        hazard_10m[map_name] = np.repeat(np.repeat(smap, k, axis=0), k, axis=1)
        if hz[h]["status"] == "available":
            hz[h]["map"] = {**meta, "url_path": f"maps/{map_name}"}
        hz[h]["per_unit"] = True

    emit({"outputs": {"susceptibility": hz}})

    # 5. item 25: change.
    epochs = change_epochs(window)
    co = stage("change", deps["run_change"], layer, epochs)
    change = co["value"] if co["status"] == "ok" else None
    change_outputs = _change_outputs(change, stages["change"], epochs, fset, mv)
    emit({"outputs": {"change": change_outputs}})

    # 6. item 22: aggregation units and wards.
    from analysis.wards import build_unit_sets, change_cells
    osm_regime = {"regime": cov["coverage_regime_flag"], "basis": "aoi",
                  "osm_density_percentile": cov["osm_density_percentile"]}
    unit_sets = build_unit_sets(layer, fset, osm_regime, hazard_10m, boundary_id)

    outputs = {
        "fractions": _aoi_fraction_outputs(layer, fset, mv),
        "observability": obs_out,
        "estimate_quality": eq_out,
        "osm_coverage": _coverage_output(cov, mv, derive_osm_claims(layer, modules)),
        "susceptibility": hz,
        "change": change_outputs,
        "aggregation": _aggregation_outputs(unit_sets, mv, fset),
    }
    result = {
        "schema": SCHEMA, "pipeline": PIPELINE, "seven_class_classifier": False,
        "request": {"aoi_label": name, "bbox": list(bbox), "window": window,
                    "boundary_layer_id": boundary_id},
        "model_version": mv, "fraction_producer": art,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_layer_id": layer.layer_id, "footprint_source": layer.footprint_source,
        "imagery": {"window": fset.get("window"), "source_image_count": fset.get("source_image_count"),
                    "observation_quality": fset.get("observation_quality")},
        "change_epochs": epochs, "stages": stages, "outputs": outputs,
        "wards": {t: {"status": b["status"], "n_units": b["n_units"]} for t, b in unit_sets.items()},
        "maps": map_meta,
        # PNG bytes for the store; analysis.store pops this before anything
        # is written or returned (it is not JSON).
        "_maps": maps,
        # Item 25's per-cell verdicts, for drawing (change.json in the store):
        # on change's own grid, which is not item 22's, so not a unit set.
        "_change_cells": change_cells(layer, change),
    }
    if "history" in change_outputs:
        result["change_epochs"] = {"monitoring": epochs["s2"][1], "end_exclusive": True,
                                   "history_start": epochs["s2"][0][0]}
        if change is not None:
            used = change["summary"]
            configuration = {"schema": used["schema"], "sources": list(used["sources"]),
                             "surveys": used["survey_sources"], "interpreter": used["semantic_model"]}
            if C.sha256_json(configuration) != mv["artifacts"]["change_history"]:
                raise RuntimeError("change source or model configuration changed during the run; retry")
            result["_change_archive"] = change["archive"]
    if annual_provider:
        from analysis.store import RESULTS_ROOT
        as_of = date.fromisoformat(result["created_utc"][:10])
        years = [as_of.year - 5, as_of.year]
        annual = run_stage("annual_change", annual_provider, bbox, years, as_of, mv["version_id"],
                           results_root or RESULTS_ROOT, timeout_s=STAGE_TIMEOUT_S["context"])
        import resource
        import sys
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        result["process_peak_rss_mib"] = round(rss / (1048576 if sys.platform == "darwin" else 1024), 1)
        result["annual_change"] = {"status": annual["status"], "elapsed_s": annual["elapsed_s"], "years": years}
        if annual["status"] == "ok":
            result["annual_change"].update({k: v for k, v in annual["value"].items() if k not in ("cells", "pictures")})
    C.check_result(result)
    result["validation_summary"] = C.label_summary(result)
    result["runtime_s"] = round(time.time() - t0, 1)
    return result, unit_sets
