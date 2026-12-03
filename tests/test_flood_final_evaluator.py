"""validation/evaluate.py, manifests.py, inputs.py: the bar, the lock, joining, the draw and the upstream means."""
import json

import numpy as np
import pytest

from validation import chips, inputs, manifests, registry, scenario
from validation import evaluate as E
from validation import grid as G
from validation import protocol as P


def test_auc_by_hand_and_ties():
    assert E.auc([3, 4], [1, 2]) == 1.0
    assert E.auc([1, 2], [3, 4]) == 0.0
    assert E.auc([1, 1], [1, 1]) == 0.5
    assert E.auc([2, 1], [1, 0]) == pytest.approx(3.5 / 4)
    with pytest.raises(ValueError):
        E.auc([np.nan], [1])


def _box(n=200, good=True, seed=0):
    r = np.random.default_rng(seed)
    f = np.arange(n) < n // 2
    s = np.where(f, 1.0, 0.0) + r.normal(0, .1, n) if good else r.normal(size=n)
    return s, r.normal(size=n), f, ~f


def test_event_auc_pools_boxes_and_needs_fifty_of_each():
    a = E.event_auc([_box(seed=1), _box(seed=2)])
    assert a["flooded"] == 200 and a["candidate_auc"] > .99
    assert E.event_auc([_box(n=80)]) is None


def test_both_methods_are_scored_on_the_same_cells():
    s, b, f, d = _box()
    b[:10] = np.nan
    assert E.event_auc([(s, b, f, d)])["flooded"] == 90


def rows(c, b):
    return [{"event": str(k), "candidate_auc": x, "baseline_auc": y} for k, (x, y) in enumerate(zip(c, b))]


@pytest.mark.parametrize("c,b,want", [
    ([.8, .7], [.6, .6], "validated"), ([.6, .6], [.8, .7], "validated_baseline"),
    ([.75, .75], [.75, .75], "validated_baseline"), ([.69, .70], [.5, .5], "unavailable"),
    ([.70, .70], [.5, .5], "validated"), ([.99], [.5], "unavailable"), ([], [], "unavailable")])
def test_classification_bar(c, b, want):
    assert E.decide_classification(rows(c, b))[0] == want


@pytest.mark.parametrize("iou,cap,want", [
    ([.3, .3], [.7, .7], "validated"), ([.9, .9], [.69, 1], "unavailable"), ([.1, .4], [1, 1], "unavailable"),
    ([.9], [1], "unavailable")])
def test_scenario_bar(iou, cap, want):
    r = [{"event": str(k), "iou": i, "capture": c} for k, (i, c) in enumerate(zip(iou, cap))]
    assert E.decide_scenario(r)[0] == want


def test_overlap():
    p, r = np.zeros((4, 4), bool), np.zeros((4, 4), bool)
    p[:2], r[1:3] = True, True
    assert E.overlap(p, r, [(1, 0), (2, 0)]) == (pytest.approx(4 / 12), .5)


def test_lock_refuses_any_change(tmp_path):
    for g, f in (("validation", "protocol.py"), ("validation/methods", "fluvial.py"), ("data/validation/manifests", "fluvial.json")):
        (tmp_path / g).mkdir(parents=True, exist_ok=True)
        (tmp_path / g / f).write_text("a")
    lock = {"sha256": E.hashes(str(tmp_path))}
    assert E.check(str(tmp_path), lock)
    (tmp_path / "validation/methods/fluvial.py").write_text("b")
    with pytest.raises(E.Refused, match="methods"):
        E.check(str(tmp_path), lock)
    (tmp_path / "validation/methods/fluvial.py").write_text("a")
    (tmp_path / "data/validation/manifests/new.json").write_text("{}")
    with pytest.raises(E.Refused, match="manifests"):
        E.check(str(tmp_path), lock)


def test_a_type_is_scored_once(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "RESULTS", str(tmp_path))
    E.write("x", {"a": 1})
    r = json.load(open(tmp_path / "x.json"))
    assert r["result_sha256"] == E.content_sha(r)
    with pytest.raises(E.Refused):
        E.write("x", {"a": 2})
    with pytest.raises(E.Refused):
        E.score("x")


def test_cause_groups():
    assert P.cause_group("Heavy Rain")[0] == "fluvial"
    assert P.cause_group("Torrential Rain")[0] == "flash_flood"
    assert P.cause_group("Tropical storm, surge")[0] == "coastal"
    assert P.cause_group("Dam release and heavy rain")[0] is None
    assert P.cause_group("Snowmelt and monsoonal rain")[0] is None
    assert P.cause_group("Ice jam")[0] is None and P.cause_group(None)[0] is None


def rec(i, src="GFD v1", date="2010-01-01", c=(0, 0)):
    return {"id": i, "source": src, "date": [date, date], "centre": c}


def test_only_different_sources_are_joined():
    a, b, c = rec("a"), rec("b", "Copernicus EMS", "2010-01-07", (3, 0)), rec("c", date="2010-01-03")
    ev, pairs = manifests.join([a, b, c])
    assert sorted(len(e) for e in ev) == [3] and pairs == 1
    ev, _ = manifests.join([a, c])
    assert len(ev) == 2
    ev, _ = manifests.join([a, rec("d", "Copernicus EMS", "2010-01-09")])
    assert len(ev) == 2
    ev, _ = manifests.join([a, rec("d", "Copernicus EMS", "2010-01-02", (9, 0))])
    assert len(ev) == 2


def test_draw_is_deterministic_and_capped():
    mk = lambda: [[rec(f"e{k:02d}")] for k in range(30)]
    a, b = mk(), mk()[::-1]
    assert manifests.draw(a) == manifests.draw(b)
    used = [r["id"] for e in a for r in e if r["status"] == "used"]
    assert len(used) == 20 and sorted(used) == sorted(r["id"] for e in b for r in e if r["status"] == "used")


def test_registry_distance():
    u = [{"src": "s", "id": "i", "bbox": [0, 0, 1, 1]}]
    assert registry.hits([1.005, 0, 2, 1], u) and not registry.hits([1.02, 0, 2, 1], u)


def test_usable_needs_every_input():
    from validation.methods import flash_flood as M
    n = np.ones((4, 4))
    c = {"land": n > 0, "elevation_m": n, "hand_m": n, "upa_km2": n, "rain3h_mm_h": None}
    ok, why = chips.usable("flash_flood", c, None, M)
    assert ok is None and "rain3h" in why
    c["rain3h_mm_h"] = n * np.nan
    assert chips.usable("flash_flood", c, None, M)[0] is None
    c["rain3h_mm_h"] = n.copy()
    c["upa_km2"] = n.copy()
    c["upa_km2"][0, 0] = 0
    ok, _ = chips.usable("flash_flood", c, None, M)
    assert ok.sum() == 15


def test_inland_box_has_no_coast():
    from validation.methods import coastal as M
    n = np.ones((3, 3))
    ok, why = chips.usable("coastal", {"land": n > 0, "elevation_m": n}, None, M)
    assert ok is None and "coastline" in why


def test_out_of_range_inputs_are_missing():
    assert np.isnan(inputs.ranged([-9999.0, 1e6], "elevation_m")).all()
    assert np.isnan(inputs.ranged([-1.0], "rain72_mm")).all()


def test_upstream_mean_on_a_small_network():
    # three cells flow east into a fourth; a fifth, north of it, flows south into it
    d = np.array([[0, 0, 0, 4, 0], [1, 1, 1, 1, 0]], float)
    a = np.array([[0, 0, 0, 0, 0], [0, 1, 2, 4, 5]], float)
    d[0, [0, 1, 2, 4]] = np.nan
    a[0, [0, 1, 2, 4]] = np.nan
    f = np.array([[9, 9, 9, 10, 9], [1, 2, 3, 4, 5]], float)
    m = inputs.upstream_mean(d, a, f, np.ones_like(f))
    assert m[1, 2] == pytest.approx(2) and m[1, 3] == pytest.approx((1 + 2 + 3 + 4 + 10) / 5)
    f[1, 0] = np.nan                                  # one missing upstream value: everything downstream is missing
    m = inputs.upstream_mean(d, a, f, np.ones_like(f))
    assert np.isnan(m[1, 1:]).all() and m[0, 3] == 10


def test_upstream_mean_refuses_a_catchment_that_leaves_the_window():
    d, a = np.full((1, 3), 1.0), np.array([[5000.0, 5001.0, 5002.0]])
    assert np.isnan(inputs.upstream_mean(d, a, np.ones((1, 3)), np.ones((1, 3)))).all()


def test_event_window():
    e = {"source": "GFD v1", "began": "2010-01-01", "ended": "2010-01-03"}
    assert [x.isoformat() for x in inputs.event_window(e)] == ["2010-01-01", "2010-01-04"]
    e = {"source": "Copernicus EMS", "began": "2024-05-10", "ended": "2024-05-10"}
    assert [x.isoformat() for x in inputs.event_window(e)] == ["2024-05-08", "2024-05-11"]


def test_grid_and_largest_patch():
    g = G.box_grid(10.0, 45.0, 20000, 250)
    assert g["shape"] == [80, 80]
    lon, lat = G.cell_lonlat(g)
    assert abs(lon.mean() - 10) < .01 and abs(lat.mean() - 45) < .01
    m = np.zeros((10, 10), bool)
    m[0, 0] = m[5, 5] = m[6, 6] = m[7, 5] = True
    assert G.largest_patch(m)[2] == 3 and G.largest_patch(np.zeros((3, 3), bool)) is None


def test_corridor_samples_are_spaced_and_on_the_reference():
    ref = np.zeros((20, 120), bool)
    ref[9:12, 5:115] = True
    s = scenario.samples(ref)
    assert 8 <= len(s) <= 14 and all(ref[p] for p in s)
    d = [np.hypot(a[0] - b[0], a[1] - b[1]) * 30 for k, a in enumerate(s) for b in s[:k]]
    assert min(d) >= 250


def test_a_failed_settlement_lookup_is_raised(monkeypatch):
    def boom(*a, **k):
        raise OSError("down")
    monkeypatch.setattr(scenario.urllib.request, "urlopen", boom)
    with pytest.raises(RuntimeError):
        scenario.fetch_settlements("gya_2014")


def test_a_failed_canal_lookup_is_raised(monkeypatch):
    from validation import m3
    monkeypatch.setattr(m3, "PLAIN_PBF", {"x": ("no_such_extract",)})
    g = {"crs": "EPSG:32642", "transform": [30.0, 0, 300000.0, 0, -30.0, 2900000.0], "shape": [10, 10]}
    with pytest.raises(Exception):
        m3.canals_strict(g, "x")


def test_split_exports_read_as_one_raster(tmp_path):
    import rasterio
    from affine import Affine
    from rasterio.windows import Window
    from validation import gfd
    a = np.arange(5 * 4 * 12, dtype=np.float32).reshape(5, 4, 12)
    t = Affine(.01, 0, 10, 0, -.01, 50)
    ps = []
    for k, (c0, c1) in enumerate(((0, 7), (7, 12))):
        p = str(tmp_path / f"{k}.tif")
        with rasterio.open(p, "w", driver="GTiff", height=4, width=c1 - c0, count=5, dtype="float32", crs="EPSG:4326",
                           transform=t * Affine.translation(c0, 0)) as d:
            d.write(a[:, :, c0:c1])
        ps.append(p)
    with gfd._Tiles(ps[::-1]) as m:
        assert (m.height, m.width) == (4, 12)
        assert np.array_equal(m.read(2, Window(5, 1, 4, 2)), a[1, 1:3, 5:9])


AC, BAT = "Now drawing from 'AC Power'\n -InternalBattery-0\t%d%%; charging", "Now drawing from 'Battery Power'\n -InternalBattery-0\t%d%%; discharging"


@pytest.mark.parametrize("text,paused,low", [
    (AC % 5, False, False), (AC % 5, True, False),                          # plugged in: never paused
    (BAT % 20, False, False), (BAT % 19, False, True), (BAT % 100, False, False),
    (BAT % 25, True, True), (BAT % 30, True, True), (BAT % 31, True, False), (BAT % 25, False, False)])
def test_battery_pauses_below_20_and_resumes_above_30(text, paused, low):
    from validation import guard
    assert guard.battery_low(text, paused) is low


def test_guard_keeps_the_disk_and_memory_limits(monkeypatch):
    from validation import guard
    out = {"pmset": BAT % 90, "memory_pressure": "System-wide memory free percentage: 50%\n"}
    monkeypatch.setattr(guard, "_out", lambda *c: out[c[0]])
    free = [17e9]
    monkeypatch.setattr(guard.shutil, "disk_usage", lambda p: type("U", (), {"free": free[0]})())
    assert guard._reason() is None
    out["memory_pressure"] = "System-wide memory free percentage: 9%\n"
    assert guard._reason() == "memory free 9%"
    out["memory_pressure"] = "System-wide memory free percentage: 50%\n"
    free[0] = 15.9e9
    assert guard._reason() == "less than 16 GB free"
