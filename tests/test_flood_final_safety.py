"""FLOOD_FINAL_PLAN.md step 1: missing data is never a score."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from analysis import contract as C, flood_records as R, store
from perception.hydrological_surfaces import compute_hydrological_surfaces
from susceptibility import coastal, flash_flood, fluvial, inputs, pluvial, waterlogging
from tests import analysis_synth as S


def _rasters(drop=(), **over):
    r = S.fake_hydro_rasters(None, None, (4, 4), "EPSG:32643", 2026)
    for k in drop:
        del r["layers"][k]
    for k, v in over.items():
        r["layers"][k]["raster"] = np.full((4, 4), v, dtype=np.float32)
    return r


def _no_score(out):
    assert out["status"] == "insufficient_evidence"
    assert out.get("aoi_mean_score") is None and out.get("aoi_mean_class") is None


@pytest.mark.parametrize("cat", [{}, None, {"water": float("nan")}, {"water": -1.0},
                                 {"water": 140.0}, {"water": 70.0, "bare": 60.0},
                                 {"water": None, "bare": 40.0}])
def test_empty_or_out_of_range_land_cover_is_not_a_surface(cat):
    hs = compute_hydrological_surfaces(cat)
    assert hs["status"] == "insufficient_evidence" and hs["impervious_fraction_pct"] is None


@pytest.mark.parametrize("bad", [np.nan, -0.1, 1.2])
def test_missing_or_out_of_range_imperviousness_has_no_pluvial_score(bad):
    dem = inputs.surface(np.add.outer(np.arange(4.0), np.arange(4.0)), "d", "m", "unvalidated")
    ok = inputs.surface(np.full((4, 4), 0.3), "b", "m", "placeholder")
    broken = inputs.surface(np.full((4, 4), bad), "b", "m", "placeholder")
    _no_score(pluvial.compute_pluvial_susceptibility(dem=dem, impervious=broken, conduits=ok,
                                                     design_storm_mm=50.0))
    _no_score(pluvial.compute_pluvial_susceptibility(dem=dem, impervious=ok, conduits=None,
                                                     design_storm_mm=50.0))


def test_missing_hand_has_no_score():
    for f in (fluvial.compute_fluvial_susceptibility, flash_flood.compute_flash_flood_susceptibility,
              waterlogging.compute_waterlogging_susceptibility):
        _no_score(f(_rasters(drop=("hand_m",))))
        _no_score(f(_rasters(hand_m=99999.0)))


def test_missing_rainfall_has_no_score():
    _no_score(flash_flood.compute_flash_flood_susceptibility(_rasters(drop=("rain_intensity_mm_h",))))
    _no_score(flash_flood.compute_flash_flood_susceptibility(_rasters(rain_intensity_mm_h=-5.0)))


def test_missing_elevation_has_no_coastal_score():
    _no_score(coastal.compute_coastal_susceptibility(
        {"status": "available", "distance_km": 1.0, "coastal_connectivity": True}, None))


def test_a_failed_osm_lookup_is_not_no_roads():
    layer = SimpleNamespace(fetch={"unavailable": ["residential"]})
    with pytest.raises(ValueError, match="OSM lookup failed"):
        inputs.road_conduits(layer, None, (4, 4))


def test_no_flood_value_map_or_retired_word_in_a_run():
    r, _ = S.run()
    for o in r["outputs"]["susceptibility"].values():
        assert o["value"] is None and o["tier"] is None
        assert o["validation_status"] == "unavailable"
    assert "experimental" not in json.dumps({k: v for k, v in r.items() if k[0] != "_"})


def test_old_stored_flood_scores_are_never_served(tmp_path):
    r, _ = S.run()
    old = json.loads(json.dumps({k: v for k, v in r.items() if not k.startswith("_")}))
    old["outputs"]["susceptibility"]["fluvial"].update(
        value=0.9, tier="very_high", status="available", validation_status="experimental")
    rid = "r" + "0" * 24
    store.put(rid, old, {}, str(tmp_path), maps={"fluvial_susceptibility": b"x"})
    got = store.get(rid, str(tmp_path))
    o = got["outputs"]["susceptibility"]["fluvial"]
    assert o["value"] is None and o["status"] == "unavailable" and o["tier"] is None
    assert "experimental" not in json.dumps(got)
    assert store.get_map(rid, "fluvial_susceptibility", str(tmp_path)) is None


def test_a_tampered_or_foreign_record_counts_as_none(tmp_path):
    rec = {"type": "fluvial", "outcome": "validated", "reason": "x"}
    rec["result_sha256"] = R.record_sha256(rec)
    (tmp_path / "fluvial.json").write_text(json.dumps(rec))
    assert R.status_of("fluvial", str(tmp_path))[0] == "validated"
    (tmp_path / "fluvial.json").write_text(json.dumps(dict(rec, reason="edited")))
    assert R.status_of("fluvial", str(tmp_path)) == ("unavailable", R.IN_PROGRESS)
    (tmp_path / "coastal.json").write_text(json.dumps(rec))
    assert R.status_of("coastal", str(tmp_path)) == ("unavailable", R.IN_PROGRESS)


def test_unavailable_never_carries_a_value():
    mv = C.model_version({"p": "1"}, commit={"commit": "c", "diff_sha256": None})
    with pytest.raises(C.ContractError):
        C.output(0.0, validation_status="unavailable", coverage=C.coverage(1.0, "x"),
                 data_sources=["s"], model_version=mv)


def test_the_retired_word_is_nowhere_in_the_web_source():
    from pathlib import Path
    src = Path(__file__).parent.parent / "web" / "src"
    hits = [str(p.relative_to(src)) for p in src.rglob("*")
            if p.suffix in (".js", ".jsx", ".css") and "experimental" in p.read_text().lower()]
    assert hits == []
