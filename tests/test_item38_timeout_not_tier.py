"""Item 38 (C27): a timeout produces status "timeout", never a tier.
Acceptance: two runs of the same wards give identical tiers, or explicitly
differing `status` fields explaining why."""
import pytest
from shapely.geometry import box

import zonal.hazard_screening as Z
from tests import analysis_synth as S

HAND = {"status": "available", "mean_hnd_m": 3.0, "min_hnd_m": 0.0, "max_hnd_m": 9.0,
        "river_connectivity": True, "max_upstream_area_km2": 20.0, "buffer_km": 5}
RAIN = {"status": "available", "mean_annual_mm": 2200.0}


@pytest.fixture
def ward_sources(monkeypatch):
    monkeypatch.setattr(Z, "get_merit_hand_context", lambda *a: dict(HAND))
    monkeypatch.setattr(Z, "get_fabdem_elevation_stats",
                        lambda *a: {"status": "available", "mean_elevation_m": 8.0})
    monkeypatch.setattr(Z, "get_coastline_context",
                        lambda *a: {"status": "available", "distance_km": 1.0,
                                    "coastal_connectivity": True})
    # item 26 Phase 1a: fluvial and flash flood read per-pixel rasters
    monkeypatch.setattr(Z, "fetch_hydro_rasters",
                        lambda bbox, t, shape, crs, year, rainfall=True:
                        S.fake_hydro_rasters(bbox, t, shape, crs, year))
    real = Z._call_with_timeout
    timeouts = set()

    def call(func, *a, **k):
        if func.__name__ in timeouts or getattr(func, "_name", None) in timeouts:
            raise TimeoutError(f"{func.__name__}() did not return within 90s")
        return real(func, *a, **k)
    monkeypatch.setattr(Z, "_call_with_timeout", call)
    return timeouts


def _ward():
    return Z.compute_ward_hazard_screening(1, "G/N", box(72.84, 19.04, 72.85, 19.05), dict(RAIN))


def _consistent(a, b):
    """The acceptance: same tier, or statuses that differ and say why."""
    for h in ("fluvial", "coastal", "flash_flood"):
        x, y = a["hazards"][h], b["hazards"][h]
        assert x["tier"] == y["tier"] or (x["status"] != y["status"] and
                                          "timeout" in (x["status"], y["status"])), h


def test_ward_timeout_is_a_status_not_a_tier(ward_sources):
    clean = _ward()
    ward_sources.add("<lambda>")            # every source is a lambda here: time out all
    timed = _ward()
    for h in ("fluvial", "coastal", "flash_flood"):
        b = timed["hazards"][h]
        assert b["status"] == "timeout" and b["tier"] is None and b["score"] is None, h
        assert "timed out" in b["error"]
    _consistent(clean, timed)


def test_partial_timeout_cannot_mint_a_different_tier(ward_sources, monkeypatch):
    """The per-pixel rasters alone time out (item 26 Phase 1a: they are
    fluvial's and flash flood's only scored input). Neither may emit a tier;
    coastal, which does not read them, keeps the clean run's tier."""
    clean = _ward()
    monkeypatch.setattr(Z, "fetch_hydro_rasters", _named(lambda *a, **k: None, "slow_rasters"))
    ward_sources.add("slow_rasters")
    timed = _ward()
    for h in ("fluvial", "flash_flood"):
        b = timed["hazards"][h]
        assert b["status"] == "timeout" and b["tier"] is None, h
        assert b["timed_out_inputs"] == ["hydro_rasters"], h
    assert timed["hazards"]["coastal"]["tier"] == clean["hazards"]["coastal"]["tier"]
    _consistent(clean, timed)


def test_unavailable_input_keeps_its_error_at_the_ward_boundary(ward_sources, monkeypatch):
    monkeypatch.setattr(Z, "get_merit_hand_context",
                        lambda *a: {"status": "unavailable", "error": "no MERIT tiles"})
    fl = _ward()["hazards"]["fluvial"]
    assert fl["input_status"]["merit_hand"] == {"status": "unavailable", "error": "no MERIT tiles"}
    assert fl["status"] != "timeout"


def _named(fn, name):
    fn.__name__ = name
    return fn

