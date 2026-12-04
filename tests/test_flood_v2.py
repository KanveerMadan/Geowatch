"""Flood v2 (FLOOD_V2_PLAN.md): HAND, the split, the tree walk and the decision rule."""
import numpy as np
import pytest

from validation.v2 import evaluate as E
from validation.v2 import hydro, model, split


def valley(H=41, W=60, side=0.5, along=0.2):
    """A V valley draining east: the channel is row H // 2."""
    r = np.abs(np.arange(H) - H // 2)[:, None] * side
    return 100.0 - np.arange(W)[None, :] * along + r


def test_hand_is_height_above_the_valley_floor():
    d = valley()
    h, acc = hydro.hand(d, np.zeros_like(d), 30.0, channel_km2=0.05)
    mid = d.shape[0] // 2
    assert np.nanmax(np.abs(h[mid, 5:])) == 0                      # the channel itself
    np.testing.assert_allclose(h[mid - 6, 10:50], 6 * 0.5, atol=0.5)  # 6 rows up the side
    assert acc.max() == pytest.approx(d.size * 0.0009)


def test_hand_is_missing_where_no_drain_is_reached():
    d = valley()
    h, _ = hydro.hand(d, np.zeros_like(d), 30.0, channel_km2=1e9)    # nothing is big enough to be a drain
    assert np.isnan(h).all()


def test_edge_inflow_makes_an_entering_river_a_drain():
    d = valley()
    upa = np.zeros_like(d)
    upa[d.shape[0] // 2, 0] = 500.0                                   # a big river enters at the west edge
    h, _ = hydro.hand(d, upa, 30.0, channel_km2=10.0)
    assert h[d.shape[0] // 2, 1] == 0


def test_hand_nodata_stays_missing():
    d = valley()
    d[10:13, 10:13] = np.nan
    h, _ = hydro.hand(d, np.zeros_like(d), 30.0, channel_km2=0.05)
    assert np.isnan(h[10:13, 10:13]).all()


def ev(i, src, d0, d1, lon, lat, status="not drawn"):
    return {"id": i, "source": src, "date": [d0, d1], "centre": [lon, lat], "status": status}


def test_clusters_join_any_source_within_7_days_and_500_km():
    rows = [ev("a", "GFD v1", "2016-01-01", "2016-01-05", 10, 10), ev("b", "GFD v1", "2016-01-10", "2016-01-11", 11, 10),
            ev("c", "Copernicus EMS", "2016-01-15", "2016-01-16", 11, 11), ev("d", "GFD v1", "2016-03-01", "2016-03-02", 11, 10)]
    cs = sorted(split.cid(c) for c in split.clusters(rows))
    assert cs == ["a+b+c", "d"]


def test_events_before_dynamic_world_are_unavailable():
    assert split.eligible({"date": ["2014-12-31", "2015-01-02"]})[0] is False
    assert split.eligible({"date": ["2015-01-01", "2015-01-02"]})[0] is True


def test_tree_walk_follows_splits():
    # one tree: x0 <= 1 -> leaf 0 (-1.0) else node 1: x1 <= 0 -> leaf 1 (0.5) else leaf 2 (2.0)
    m = {"node_start": np.array([0, 2]), "leaf_start": np.array([0, 3]), "feat": np.array([0, 1]),
         "thr": np.array([1.0, 0.0]), "dec": np.array([2, 2], np.int8), "left": np.array([-1, -2]),
         "right": np.array([1, -3]), "leaf": np.array([-1.0, 0.5, 2.0])}
    X = np.array([[0.0, 5.0], [2.0, -1.0], [2.0, 1.0]])
    np.testing.assert_allclose(model.trees_raw(m, X), [-1.0, 0.5, 2.0])


def test_lambda_zero_is_plain_elevation():
    e = np.array([3.0, 1.0, 2.0, 5.0])
    np.testing.assert_allclose(model.combine(e, np.array([9.0, 0.0, 1.0, 2.0]), 0.0), (-(e - e.mean())) / e.std())


def rows(m, b):
    return [{"method_auc": x, "elevation_auc": y} for x, y in zip(m, b)]


def test_decide_needs_a_strict_win_and_the_bar():
    assert E.decide(rows([0.8, 0.8], [0.75, 0.75]), "M1")[0] == "validated"
    assert E.decide(rows([0.8, 0.8], [0.8, 0.8]), "M1")[0] == "validated_baseline"       # a tie
    assert E.decide(rows([0.69, 0.69], [0.6, 0.6]), "M1")[0] == "validated_baseline"     # below 0.70
    assert E.decide(rows([0.9], [0.5]), "M1")[0] == "validated_baseline"                 # one event


def test_bootstrap_is_reporting_only_and_seeded():
    r = rows([0.8, 0.7, 0.9], [0.75, 0.72, 0.8])
    a, b = E.bootstrap_gain(r), E.bootstrap_gain(r)
    assert a == b and a["decides_nothing"] and a["ci95"][0] <= a["mean_gain"] <= a["ci95"][1]
