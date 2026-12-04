"""FLOOD_V3_PLAN.md step 2: synthetic tests of the v3 methods (no network, no event data)."""
import numpy as np
import pytest

from validation.methods.common import z
from validation.v3 import methods as V
from validation.v3 import protocol as P


def test_compound_is_the_mean_of_z_scores():
    rng = np.random.default_rng(0)
    a, b = rng.normal(size=(5, 5)), rng.normal(size=(5, 5)) * 10 + 3
    assert np.allclose(V.compound_candidate([a, b]), (z(a) + z(b)) / 2)
    b[0, 0] = np.nan
    assert np.isnan(V.compound_candidate([a, b])[0, 0])
    with pytest.raises(ValueError):
        V.compound_candidate([])


def test_downstream_follows_rising_upstream_area():
    upa = np.array([[1.0, 2.0, 3.0], [np.nan, np.nan, 4.0]])
    d = V.downstream_index(upa)
    assert d[0, 0] == 1 and d[0, 1] == 5 and d[0, 2] == 5 and d[1, 2] == -1


def _river(H, W, path, upa0=20.0):
    upa = np.full((H, W), 1.0)
    wth = np.zeros((H, W))
    for k, (r, c) in enumerate(path):
        upa[r, c] = upa0 + k
        wth[r, c] = 100.0
    return upa, wth


def test_straight_uniform_river_has_no_jam_site():
    H, W, cell = 60, 200, 100.0
    path = [(30, c) for c in range(W)]
    upa, wth = _river(H, W, path)
    s, ch = V.jam_site(upa, wth, cell)
    assert ch.sum() == W
    assert np.allclose(s, 0.0)


def test_right_angle_bend_scores_upstream_within_5_km_and_near_the_channel():
    H, W, cell = 200, 200, 100.0
    path = [(100, c) for c in range(0, 100)] + [(r, 99) for r in range(101, 200)]
    upa, wth = _river(H, W, path)
    s, ch = V.jam_site(upa, wth, cell)
    # a 90 degree turn -> about 0.5 (the steepest-upstream-area step cuts the corner cell diagonally)
    assert s[100, 98] == pytest.approx(0.5, abs=0.08)
    assert s[100, 70] == pytest.approx(s[100, 98])         # 2.8 km upstream: the bend is within 5 km downstream
    assert s[100, 20] < 0.1                                # 7.9 km upstream: beyond 5 km
    assert s[85, 70] == pytest.approx(s[100, 70])          # 1.5 km from the channel: takes its channel cell's value
    assert s[60, 70] == 0.0                                # 4 km from the channel: 0


def test_narrowing_scores_the_width_drop():
    H, W, cell = 40, 200, 100.0
    path = [(20, c) for c in range(W)]
    upa, wth = _river(H, W, path)
    wth[20, 120:] = 50.0                                   # the channel halves at column 120
    s, _ = V.jam_site(upa, wth, cell)
    assert s[20, 105] == pytest.approx(0.5)                # 1 km downstream of col 110 is col 120: 1 - 50/100
    assert s[20, 150] == 0.0


def test_ice_candidate_is_z_elevation_plus_z_jam():
    rng = np.random.default_rng(1)
    e, j = rng.normal(size=(6, 6)), rng.uniform(size=(6, 6))
    assert np.allclose(V.ice_candidate(e, j), z(-e) + z(j))
    assert np.allclose(V.ice_candidate(e, np.zeros_like(e)), z(-e))      # no jam site: elevation
    e[2, 2] = np.nan
    assert np.isnan(V.ice_candidate(e, j)[2, 2])


def _valley(H=80, W=200, cell=30.0):
    rr, cc = np.mgrid[0:H, 0:W]
    elev = 100.0 - 0.01 * cc * cell + 0.05 * np.abs(rr - H // 2) * cell
    path = [(H // 2, c) for c in range(W)]
    return elev, path


def test_volume_spread_stops_at_the_released_volume_and_takes_the_lowest_cells_first():
    elev, path = _valley()
    small = V.volume_spread(elev, path, 2e5, 10.0)
    big = V.volume_spread(elev, path, 2e6, 10.0)
    assert small.sum() < big.sum() and not (small & ~big).any()
    hap, stage, _ = V.reach_stages(elev, path, 2e5, 10.0)
    held = (900.0 * (stage - hap))[small].sum()
    assert held >= 2e5 and held - (900.0 * (stage - hap))[small].min() < 2e5
    assert np.nanmax(hap[small]) <= np.nanmin(hap[~small & (hap < stage)]) + 1e-9


def test_volume_spread_is_capped_by_the_stage():
    elev, path = _valley()
    huge = V.volume_spread(elev, path, 1e12, 10.0)
    hap, stage, _ = V.reach_stages(elev, path, 1e12, 10.0)
    assert np.array_equal(huge, np.isfinite(hap) & (hap < stage))


def test_missing_inputs_give_no_corridor():
    elev, path = _valley()
    assert V.volume_spread(elev, path, np.nan, 10.0) is None
    assert V.volume_spread(elev, path[:1], 1e5, 10.0) is None
    assert V.tailings_corridor(elev, path, 0.0) is None
    c = V.tailings_corridor(elev, path, 1e6)
    assert c.dtype == bool and c[tuple(np.array(path).T)].all()


def test_jam_grid_nests_in_the_scoring_grid():
    g = {"crs": "EPSG:32633", "transform": [250.0, 0.0, 1000.0, 0.0, -250.0, 9000.0], "shape": [80, 80]}
    fg, k, m = V.jam_grid(g)
    assert k == 3 and fg["transform"][0] == pytest.approx(250 / 3)
    assert fg["transform"][2] + m * fg["transform"][0] == pytest.approx(1000.0)
    assert m * fg["transform"][0] >= P.JAM_MARGIN_M


def test_decide_follows_rule_3():
    from validation.v3.evaluate import decide
    r = lambda m, e: {"method_auc": m, "elevation_auc": e}
    assert decide([r(0.8, 0.7)], "x")[0] == "unavailable"                     # one cluster
    assert decide([r(0.8, 0.7), r(0.8, 0.7)], "x")[0] == "validated"
    assert decide([r(0.75, 0.75), r(0.75, 0.75)], "x")[0] == "validated_baseline"   # a tie is not strictly higher
    assert decide([r(0.6, 0.72), r(0.6, 0.72)], "x")[0] == "validated_baseline"
    assert decide([r(0.6, 0.65), r(0.6, 0.65)], "x")[0] == "unavailable"
