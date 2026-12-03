"""Offline stand-ins for the analysis pipeline's external fetches (Earth
Engine, Overpass), on the vector-track synthetic layer. Not a test module."""
import time

import numpy as np

from analysis.fractions import StandInFractions
from tests.vector_synth import BBOX, _fix_ns, _grid_ways, _layer, _rows_of_huts

WINDOW = {"start": "2026-01-01", "end": "2026-03-31", "mode": "manual"}
COMMIT = {"commit": "0" * 40, "dirty": False, "diff_sha256": None}


def synth_layer():
    ws = _grid_ways()
    ws[1] = _fix_ns(ws[1])
    return _layer(ws, footprints=_rows_of_huts())


class SynthProducer(StandInFractions):
    """The stand-in producer with a synthetic composite: vegetation on the
    left third, water on a strip, and an unobserved (cloud) corner."""
    def __init__(self, unobserved_all=False, **kw):
        super().__init__(**kw)
        self.unobserved_all = unobserved_all

    def fetch_composite(self, layer, transform, shape, window):
        H, W = shape
        ndvi = np.full(shape, 0.1, dtype=np.float32)
        ndvi[:, : W // 3] = 0.6
        mndwi = np.full(shape, -0.3, dtype=np.float32)
        mndwi[H // 2: H // 2 + 3, :] = 0.4
        obs = np.full(shape, 10, dtype=np.int32)
        obs[: H // 5, : W // 5] = 0
        if self.unobserved_all:
            obs[:] = 0
        return {"ndvi": ndvi, "mndwi": mndwi, "valid_obs": obs, "window": window,
                "source_image_count": 12,
                "observation_quality": {"status": "available", "valid_observation_pct": 90.0}}


def sleeper(seconds):
    def f():
        time.sleep(seconds)
        return {"status": "available"}
    return f


def fake_hydro_rasters(bbox, transform, shape, crs, ref_year):
    """Per-pixel hydrology inputs (item 26 Phase 1a) on the given grid: HAND
    rising west to east, gentle slope, steep surroundings, one rainfall value.
    Declared with the real fetch's source and method strings (C70 compares them)."""
    from susceptibility.hydro_rasters import SOURCES
    from susceptibility.inputs import surface
    H, W = shape
    _, x = np.mgrid[0:H, 0:W]
    vals = {"hand_m": 0.5 + 0.2 * x, "upa_near_km2": np.full(shape, 20.0),
            "slope_deg": np.full(shape, 1.0), "relief_slope_deg": np.full(shape, 6.0),
            "rain_annual_mm": np.full(shape, 2200.0), "rain_intensity_mm_h": np.full(shape, 12.0),
            # flood round 4's layers
            "upa_flash_km2": np.full(shape, 5.0), "clay_pct": np.full(shape, 30.0),
            "rain_design_day_mm": np.full(shape, 90.0),
            "jrc_water_freq": 0.02 * x, "s1_water_freq": np.full(shape, 0.1)}
    return {"status": "available", "transform": transform, "shape": tuple(shape), "crs": crs,
            "ref_year": ref_year, "errors": {},
            "layers": {k: surface(v, *SOURCES[k], "unvalidated")
                       for k, v in vals.items()}}


def fake_change(layer, epochs):
    from vector import change, fractions, units
    tr, shape = fractions.grid_for(layer)
    n = len(units.grid_units(layer, tr))
    rng = np.random.default_rng(0)
    out = {"fractions": {}}
    for f in ("built", "vegetation", "water"):
        if f == "built" and not epochs.get("built"):
            continue
        va, vb = rng.random(n), rng.random(n)
        r = change.detect(f, va, vb, np.ones(n), np.ones(n), 0.05)
        r["validation_status"] = "unvalidated" if f == "built" else "placeholder"
        out["fractions"][f] = r
    return out


def fake_cause_counts(layer, transform, shape, window, cct):
    """12 scenes everywhere; 2 cloudy everywhere, 1 shadowed on the top
    half, none snowy."""
    H, W = shape
    sh = np.zeros(shape)
    sh[: H // 2] = 1
    return {"n_scene": np.full(shape, 12.0), "cloud_nodata": np.full(shape, 2.0),
            "fully_shadowed": sh, "transient_snow": np.zeros(shape)}


def deps(**overrides):
    d = {"init_ee": lambda: None, "load_layer": lambda name, bbox: synth_layer(),
         "run_change": fake_change, "fetch_cause_counts": fake_cause_counts}
    d.update(overrides)
    return d


def run(producer=None, **kw):
    from analysis.run import run_analysis
    return run_analysis(BBOX, WINDOW, name="synth", producer=producer or SynthProducer(),
                        deps=kw.pop("deps", None) or deps(), commit=COMMIT, **kw)
