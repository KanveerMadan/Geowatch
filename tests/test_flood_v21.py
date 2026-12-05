"""Flood v2.1 (FLOOD_V21_PLAN.md): the one change (GHSL built-up epoch), v2's numbers unchanged, own paths."""
import os

import numpy as np

from validation.v2 import protocol as P2
from validation.v21 import evaluate as E
from validation.v21 import features as F
from validation.v21 import protocol as P
from validation.v21 import split


def test_ghsl_epoch_is_at_or_just_before_the_year():
    assert P.ghsl_epoch(1999) is None
    assert [P.ghsl_epoch(y) for y in (2000, 2003, 2005, 2009, 2010, 2014, 2015, 2019, 2020, 2025)] == \
        [2000, 2000, 2005, 2005, 2010, 2010, 2015, 2015, 2020, 2020]


def test_only_the_built_up_rule_changes_eligibility():
    assert split.eligible({"date": ["2003-04-01", "2003-04-10"]}) == (True, None)
    ok, why = split.eligible({"date": ["1998-04-01", "1998-04-10"]})
    assert not ok and "GHSL" in why


def test_every_v2_number_is_unchanged():
    for k in ("SEED", "N_TEST", "JOIN_DAYS", "JOIN_KM", "TEST_GAP_KM", "MEAN_AUC_MIN", "MIN_EVENTS", "MIN_FLOODED",
              "LAMBDAS", "LGBM", "MONOTONE", "FEATURES", "PRODUCT_AREA_KM2", "PRODUCT_MAX_MB", "BOOTSTRAP_N",
              "JRC_MIN_MONTHS", "CHANNEL_KM2", "WINDOW_MARGIN_M"):
        assert getattr(P, k) == getattr(P2, k), k
    assert P.features("snowmelt") == P2.features("snowmelt")


def test_v21_writes_only_its_own_paths():
    assert P.TYPES == ("snowmelt",)
    for p in (P.CACHE, P.MANIFESTS, P.MODELS, P.RESULTS):
        assert "v21" in p and p not in (P2.CACHE, P2.MANIFESTS, P2.MODELS, P2.RESULTS)
    assert E.TAG == "flood-v21-lock" and E.LOCK.endswith(os.path.join("v21", "lock.json"))


def test_snowmelt_feature_is_the_chip_input_or_missing(monkeypatch):
    """compute_grid with Earth Engine stubbed: M8's swe input passes through; a missing one is NaN (never filled)."""
    H, W = 3, 4
    g = {"crs": "EPSG:3857", "transform": [250.0, 0.0, 0.0, 0.0, -250.0, 1000.0], "shape": [H, W]}
    win, k, m = F.fine_grid(g)
    dem = np.add.outer(np.arange(win["shape"][0]), np.arange(win["shape"][1])).astype(float)
    monkeypatch.setattr(F, "ee_fine", lambda w: (dem, np.zeros_like(dem)))
    monkeypatch.setattr(F, "ee_cell", lambda g_, y: {"chan_dist_m": np.zeros((H, W)), "past_water": np.zeros((H, W)),
                                                     "clay": np.zeros((H, W)), "built": np.zeros((H, W))})
    monkeypatch.setattr(F.hydro, "hand", lambda d, u, c, ch: (np.zeros_like(d), None))
    swe = np.arange(12.0).reshape(H, W)
    f = F.compute_grid("snowmelt", g, 2004, np.ones((H, W)), swe)
    np.testing.assert_array_equal(f["swe_loss_m"], swe)
    assert set(P.features("snowmelt")) <= set(f)
    assert np.isnan(F.compute_grid("snowmelt", g, 2004, np.ones((H, W)), None)["swe_loss_m"]).all()
    assert "swe_loss_m" not in F.compute_grid("fluvial", g, 2004, np.ones((H, W)), swe)


def test_decision_rule_is_v2s():
    rows = [{"method_auc": .80, "elevation_auc": .75}, {"method_auc": .70, "elevation_auc": .72}]
    assert E.decide(rows, "M8 Snowmelt")[0] == "validated"
    assert E.decide(rows[:1], "M8 Snowmelt")[0] == "validated_baseline"
    tie = [{"method_auc": .75, "elevation_auc": .75}] * 2
    assert E.decide(tie, "M8 Snowmelt")[0] == "validated_baseline"


def test_lean_upstream_mean_is_identical_to_v1s():
    """validation.v21.area.upstream_mean_at == validation.inputs.upstream_mean, bit for bit, on a synthetic D8 field
    with missing values, sinks, edges and cells whose catchment leaves the window."""
    from validation import inputs as I
    from validation.v21 import area as A
    rng = np.random.default_rng(7)
    H, W = 60, 70
    codes = np.array(list(I.D8))
    d = codes[rng.integers(0, 8, (H, W))].astype(float)
    d[rng.random((H, W)) < 0.02] = np.nan
    acc = rng.integers(1, 500, (H, W)).astype(float)
    acc[rng.random((H, W)) < 0.02] = np.nan
    field = rng.normal(size=(H, W))
    field[rng.random((H, W)) < 0.01] = np.nan
    lat1 = np.linspace(60.0, 59.7, H)
    want = I.upstream_mean(d, acc, field, np.cos(np.radians(np.broadcast_to(lat1[:, None], (H, W)))))
    cells = np.arange(H * W)
    got = A.upstream_mean_at({"d": d.copy(), "a": acc}, [field.copy()], lat1, cells)
    np.testing.assert_array_equal(got, want.ravel())
    # float32 inputs (what the area fetches; Earth Engine sends float32) give the same values
    got32 = A.upstream_mean_at({"d": d.astype(np.float32), "a": acc.astype(np.float32)}, [field.copy()], lat1, cells)
    np.testing.assert_array_equal(got32, want.ravel())
    # only some cells asked for (the area asks for the box's cells): the same values there
    for seed in range(5):
        some = np.sort(np.random.default_rng(seed).choice(H * W, 300, replace=False))
        got_some = A.upstream_mean_at({"d": d.copy(), "a": acc}, [field.copy()], lat1, some)
        np.testing.assert_array_equal(got_some, want.ravel()[some])
    block = (np.arange(20, 35)[:, None] * W + np.arange(30, 50)[None, :]).ravel()
    np.testing.assert_array_equal(A.upstream_mean_at({"d": d.copy(), "a": acc}, [field.copy()], lat1, block),
                                  want.ravel()[block])
    # a float32 field (what the area reads: Earth Engine float32 values) gives what v1 gives for those values
    f32 = field.astype(np.float32)
    want32 = I.upstream_mean(d, acc, f32.astype(np.float64), np.cos(np.radians(np.broadcast_to(lat1[:, None], (H, W)))))
    got_f32 = A.upstream_mean_at({"d": d.copy(), "a": acc}, [f32.copy()], lat1, cells)
    np.testing.assert_array_equal(got_f32, want32.ravel())
    # a chain where accumulation grows downstream: every cell complete, so values are compared, not only NaNs
    d2 = np.full((1, 6), 1.0)
    a2 = np.arange(1.0, 7.0)[None, :]
    f2 = np.arange(6.0)[None, :]
    lat2 = np.array([45.0])
    want2 = I.upstream_mean(d2, a2, f2, np.cos(np.radians(np.full((1, 6), 45.0))))
    got2 = A.upstream_mean_at({"d": d2.copy(), "a": a2}, [f2.copy()], lat2, np.arange(6))
    np.testing.assert_array_equal(got2, want2.ravel())
    assert np.isfinite(got2).all()
    np.testing.assert_array_equal(A.upstream_mean_at({"d": d2.copy(), "a": a2}, [f2.copy()], lat2, np.array([5])),
                                  want2.ravel()[[5]])
