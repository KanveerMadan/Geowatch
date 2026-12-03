"""validation/methods: definitions of FLOOD_FINAL_PLAN.md §4, and 'missing is never a score'."""
import os

import numpy as np
import pytest

from validation.methods import (coastal, common, debris_flow_glof, embankment_dam_breach, flash_flood, fluvial,
                                pluvial, snowmelt, waterlogging)

RNG = np.random.default_rng(1)


def grid(n=20):
    return {"elevation_m": RNG.normal(50, 5, (n, n)), "hand_m": RNG.gamma(2, 2, (n, n)),
            "upa_km2": RNG.gamma(2, 2, (n, n)) + .01, "rain72_mm": RNG.gamma(2, 20, (n, n)),
            "rain3h_mm_h": RNG.gamma(2, 5, (n, n)), "swe_loss_m": RNG.normal(0, .05, (n, n))}


def test_fluvial_is_the_negative_mean_of_z():
    g = grid()
    z = lambda a: (a - a.mean()) / a.std()
    assert np.allclose(fluvial.candidate(g), -(z(g["hand_m"]) + z(g["elevation_m"])) / 2)


def test_flash_and_snow_formulas():
    g = grid()
    z = lambda a: (a - a.mean()) / a.std()
    assert np.allclose(flash_flood.candidate(g),
                       z(np.log10(g["upa_km2"])) - z(g["hand_m"]) + z(g["rain3h_mm_h"]))
    assert np.allclose(snowmelt.candidate(g), -z(g["hand_m"]) + z(g["swe_loss_m"]))


@pytest.mark.parametrize("m", [fluvial, pluvial, flash_flood, snowmelt])
def test_a_missing_cell_is_not_scored_and_a_missing_layer_scores_nothing(m):
    for k in m.INPUTS:
        if k == "elevation_m" and m in (flash_flood, snowmelt):
            continue                                     # baseline only
        g = grid()
        g[k][3, 4] = np.nan
        assert np.isnan(m.candidate(g)[3, 4])
        g = grid()
        g[k][:] = np.nan
        assert np.isnan(m.candidate(g)).all()


def test_baseline_is_negative_elevation_and_keeps_missing():
    g = grid()
    g["elevation_m"][0, 0] = np.nan
    b = common.baseline(g)
    assert np.isnan(b[0, 0]) and np.allclose(b[1:], -g["elevation_m"][1:])


def test_constant_layer_is_zero_not_missing():
    assert (common.z(np.full((4, 4), 7.0)) == 0).all()
    assert np.isnan(common.z(np.full((4, 4), np.nan))).all()


def test_log_area_rejects_non_positive():
    assert np.isnan(common.log_area([0.0, -1.0, np.nan])).all()


def test_sink_depth_of_a_bowl_and_a_slope():
    a = np.full((7, 7), 10.0)
    a[3, 3] = 4.0
    d = common.sink_depth(a)
    assert d[3, 3] == 6 and d.sum() == 6
    assert common.sink_depth(np.add.outer(np.arange(6.0), np.zeros(6))).max() == 0


def test_steepest_path_leaves_the_box_downhill_and_crosses_a_pit():
    a = np.add.outer(np.arange(20.0)[::-1], np.abs(np.arange(21) - 10.0))
    p = common.steepest_path(a, (1, 10))
    assert p[0] == (1, 10) and p[-1][0] == 19
    a[10, 10] -= 30
    p = common.steepest_path(a, (1, 10))
    assert p[-1][0] in (0, 19) or p[-1][1] in (0, 20)
    assert common.steepest_path(np.full((5, 5), np.nan), (2, 2)) == []


def test_coastal_connection_rules():
    e = np.array([[0, 1.0, 1.0, 5.0, 1.0], [0, 1.0, 1.0, 5.0, 1.0], [0, 1.0, 1.0, 5.0, 1.0]])
    land = np.ones(e.shape, bool)
    land[:, 0] = False
    s = coastal.candidate({"elevation_m": e, "land": land, "water_level_m": 2.0})
    assert np.allclose(s[:, 1], 1.0)
    assert (s[:, 3:] < s[:, 1:3].min() - 1000).all()      # behind the ridge: below every connected cell
    assert np.isnan(coastal.candidate({"elevation_m": e, "land": land, "water_level_m": None})).all()
    assert np.isnan(coastal.candidate({"elevation_m": e, "land": np.ones_like(land), "water_level_m": 2.0})).all()
    e2 = e.copy()
    e2[1, 1] = np.nan
    assert np.isnan(coastal.candidate({"elevation_m": e2, "land": land, "water_level_m": 2.0})[1, 1])


def valley(n=60):
    return np.add.outer(np.arange(n)[::-1] * 1.0, np.abs(np.arange(n) - n // 2) * 2.0)


def test_glof_corridor_grows_with_volume_and_needs_one():
    e = valley()
    p = common.steepest_path(e, (1, 30))
    a, b = (debris_flow_glof.laharz_on_path(e, p, v) > 0 for v in (1e5, 1e7))
    assert a.sum() < b.sum() and (a <= b).all() and a[30, 30]
    assert debris_flow_glof.laharz_on_path(e, p, float("nan")) is None
    assert debris_flow_glof.laharz_on_path(e, [], 1e6) is None


def test_laharz_fills_the_published_cross_section():
    e = valley()
    p = [(r, 30) for r in range(60)]
    s = debris_flow_glof.laharz_on_path(e, p, 1e6)
    area = np.clip(s[25], 0, None).sum() * 30
    assert abs(area - 0.05 * 1e6 ** (2 / 3)) / area < 0.01


def test_dam_breach():
    assert embankment_dam_breach.froehlich_peak(1e6, 10) == pytest.approx(0.607 * 1e6 ** .295 * 10 ** 1.24)
    e = valley()
    p = common.steepest_path(e, (1, 30))
    a = embankment_dam_breach.corridor(e, p, 1e6, 10)
    b = embankment_dam_breach.corridor(e, p, 5e8, 40)
    assert 0 < a.sum() < b.sum() and (a <= b).all()
    assert embankment_dam_breach.corridor(e, p, float("nan"), 10) is None


def test_frozen_model_hash_is_enforced(tmp_path):
    bad = tmp_path / "m.pkl"
    bad.write_bytes(b"x")
    with pytest.raises(RuntimeError):
        waterlogging.load(str(bad))
    assert os.path.exists(waterlogging.MODEL)


class _M:
    def decision_function(self, a):
        return a[:, 0]

    def predict(self, d, raw_score):
        return np.nan_to_num(d).sum(axis=1)


def test_waterlogging_missing_feature_is_not_scored_but_structural_is():
    m = {"feats": ["elev_glo30", "clay_pct", "jrc_recurrence", "wl_canal_dist_m"], "base": _M(), "lgbm": _M(),
         "lambda": 1.0}
    X = np.ones((5, 3))
    X[:, 0] = np.arange(5)
    X[1, 1] = np.nan
    X[2, 2] = np.nan
    ev = {"wl_canal_dist_m": np.array([1, 1, 1, np.nan, 1.0])}
    s = waterlogging.candidate({"X": X, "F": ["elev_glo30", "clay_pct", "jrc_recurrence"], "ev": ev}, m)
    assert list(np.isnan(s)) == [False, True, False, True, False]
