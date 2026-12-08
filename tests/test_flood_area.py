"""analysis/flood_area.py and flood_records: the app shows what a record passed, on the area, and nothing else."""
import base64
import io
import json
import os
import subprocess
import sys

import numpy as np
import pytest

from analysis import contract as C
from analysis import flood_area as A
from analysis import flood_records as R
from analysis import flood_results
from susceptibility import waterlogging_r3 as W
from tests import analysis_synth as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MV = C.model_version({"p": "1"}, commit={"commit": "c", "diff_sha256": None})
BBOX = (72.80, 19.00, 72.82, 19.02)


def stage(key, fn):
    try:
        return {"status": "ok", "value": fn()}
    except Exception as e:          # noqa: BLE001
        return {"status": "failed", "error": str(e)}


@pytest.fixture
def land(monkeypatch):
    """A sloping land box with no water; the inputs an offline test can't fetch."""
    from validation import inputs as I

    def terrain(g):
        H, WW = g["shape"]
        z = np.add.outer(np.arange(H)[::-1].astype(float), np.arange(WW) * .01)
        return {"elevation_m": z, "hand_m": z, "upa_km2": z + 1, "land": np.ones((H, WW), bool)}
    monkeypatch.setattr(I, "terrain", terrain)
    monkeypatch.setattr(I, "jrc", lambda g: np.zeros(g["shape"]))
    monkeypatch.setattr(W, "area_score", lambda *a: (_ for _ in ()).throw(W.Missing("the OpenStreetMap look-up failed (canals)")))
    monkeypatch.setattr(A, "lakes", lambda: [])
    from validation import grid as G
    from validation.v2 import area as V2

    def v2(ty, bbox, year=None, root=None):               # the v2 river method without Earth Engine
        w, s, e, n = bbox
        g = G.box_grid((w + e) / 2, (s + n) / 2, 20000, 250)
        sc = -terrain(g)["elevation_m"]
        return g, sc, np.ones(sc.shape, bool)
    monkeypatch.setattr(V2, "area_score", v2)
    from validation.v21 import area as V21
    monkeypatch.setattr(V21, "area_score", v2)             # the v2.1 snowmelt method without Earth Engine
    from validation.v30m import area as V30

    def v30(ty, bbox, year=None, root=None):              # the 30 m rain method without Earth Engine
        w, s, e, n = bbox
        g = G.box_grid((w + e) / 2, (s + n) / 2, 2000, 30)
        sc = -terrain(g)["elevation_m"]
        return g, sc, np.ones(sc.shape, bool)
    monkeypatch.setattr(V30, "area_score", v30)


def _earlier(t):
    """The app's record before FLOOD_30M_PLAN.md: v3 for v3 types, a validated v2.1 or v2 record, else v1."""
    for d, ok in ((R.v3_dir(), lambda r: t in R.V3_TYPES), (R.v21_dir(), lambda r: r["outcome"] == "validated"),
                  (R.v2_dir(), lambda r: r["outcome"] == "validated")):
        p = os.path.join(d, f"{t}.json")
        if os.path.exists(p) and ok(json.load(open(p))) and (d != R.v21_dir() or t in R.V21_TYPES) \
                and (d != R.v2_dir() or t in R.V2_TYPES):
            return json.load(open(p))
    return R.load(t, v2=False)


def test_every_signed_record_is_readable_by_the_app():
    from validation import evaluate as E
    for f in sorted(os.listdir(R.RESULTS_DIR)):
        rec = json.load(open(os.path.join(R.RESULTS_DIR, f)))
        assert R.record_sha256(rec) == E.content_sha(rec) == rec["result_sha256"], f
        assert R.load(f[:-5], v2=False) == rec
    for d in (R.v2_dir(), R.v21_dir(), R.v3_dir(), R.v30m_dir()):
        for f in sorted(os.listdir(d)):
            rec = json.load(open(os.path.join(d, f)))
            assert R.record_sha256(rec) == E.content_sha(rec) == rec["result_sha256"], f
    for f in sorted(os.listdir(R.v30m_dir())):                 # FLOOD_30M_PLAN.md §6 decides what the app reads
        t, r30, before = f[:-5], R.load_30m(f[:-5]), _earlier(f[:-5])
        if r30["outcome"] in ("validated", "validated_baseline"):
            assert R.load(t) == r30
        elif t in R.PROVEN_250M and before and before["outcome"] in ("validated", "validated_baseline"):
            assert R.load(t) == before and R.summary(before)["scale_label"] == R.NEIGHBOURHOOD
        else:
            assert R.load(t) == r30


def test_a_validated_v2_record_replaces_v1_and_links_itself():
    rec = R.load("fluvial")
    assert rec["protocol"] == "FLOOD_V2_PLAN.md" and rec["outcome"] == "validated"
    sm = R.summary(rec)
    assert "results_v2/fluvial.json" in sm["url"] and set(sm["means"]) == {"candidate", "baseline"}
    assert R.load("fluvial", v2=False)["outcome"] == "validated_baseline"            # v1 is unchanged
    assert sm["scale_label"] == R.NEIGHBOURHOOD and sm["record_30m"]["url"].endswith("results_30m/fluvial.json")
    assert R.load("flash_flood")["outcome"] == "validated_baseline" and not R.is_v2(R.load("flash_flood"))
    rain = R.load("pluvial")                                                         # passed at 30 m
    assert R.is_v30m(rain) and rain["outcome"] == "validated" and "scale_label" not in R.summary(rain)
    assert R.summary(rain)["url"].endswith("flood-30m-results/results_30m/pluvial.json")
    assert R.load("pluvial", v2=False)["outcome"] == "validated_baseline"            # v1 is unchanged


def test_a_validated_v21_record_replaces_v1_and_v2_for_snowmelt_and_links_itself():
    rec = R.load("snowmelt")
    assert rec["protocol"] == "FLOOD_V21_PLAN.md" and rec["outcome"] == "validated" and R.is_v21(rec)
    sm = R.summary(rec)
    assert sm["url"].endswith("flood-v21-results/results_v21/snowmelt.json")
    assert set(sm["means"]) == {"candidate", "baseline"}
    assert R.load("snowmelt", v2=False)["outcome"] == "validated_baseline"           # v1 is unchanged
    v2 = json.load(open(os.path.join(R.v2_dir(), "snowmelt.json")))
    assert v2["outcome"] == "validated_baseline"                                      # v2 is unchanged
    for t in ("fluvial", "flash_flood", "pluvial", "ice_jam"):                        # no other type reads v2.1
        assert not R.is_v21(R.load(t))


def test_an_edited_v21_record_falls_back(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "results_v21").mkdir()
    v1 = json.load(open(os.path.join(R.RESULTS_DIR, "snowmelt.json")))
    v21 = json.load(open(os.path.join(R.v21_dir(), "snowmelt.json")))
    (tmp_path / "results" / "snowmelt.json").write_text(json.dumps(v1))
    (tmp_path / "results_v21" / "snowmelt.json").write_text(json.dumps(dict(v21, reason="edited")))
    assert R.load("snowmelt", str(tmp_path / "results")) == v1
    (tmp_path / "results_v21" / "snowmelt.json").write_text(json.dumps(v21))
    assert R.load("snowmelt", str(tmp_path / "results")) == v21


def test_an_edited_v2_record_falls_back_to_v1(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "results_v2").mkdir()
    v1 = json.load(open(os.path.join(R.RESULTS_DIR, "fluvial.json")))
    v2 = json.load(open(os.path.join(R.v2_dir(), "fluvial.json")))
    (tmp_path / "results" / "fluvial.json").write_text(json.dumps(v1))
    (tmp_path / "results_v2" / "fluvial.json").write_text(json.dumps(dict(v2, reason="edited")))
    assert R.load("fluvial", str(tmp_path / "results")) == v1


def test_flood_results_md_is_what_the_records_say():
    assert open(flood_results.OUT, encoding="utf-8").read() == flood_results.build()


def test_only_passed_types_have_a_value_and_each_carries_its_record(land):
    out = A.outputs(BBOX, MV, stage)
    assert set(out) == {t["module"] for t in C.FLOOD_TAXONOMY.values()}
    for m, o in out.items():
        rec = None if m in R.NOT_OFFERED else R.load(R.record_name(m))
        passed = rec is not None and rec["outcome"] != "unavailable"
        if o["value"] is not None:
            assert passed and o["validation_status"] == rec["outcome"]
            assert o["record"]["result_sha256"] == rec["result_sha256"] and o["method"] and o["map"]["png"]
        else:
            assert o["validation_status"] == "unavailable" and o["reason"]
    assert {m for m, o in out.items() if o["value"]} == {"fluvial", "pluvial", "flash_flood", "snowmelt_ice_jam"}
    assert "unavailable at 30 m" in out["waterlogging"]["reason"] and "map" not in out["waterlogging"]
    assert out["pluvial"]["method"] == A.METHOD["pluvial_30m"] and out["pluvial"]["validation_status"] == "validated"
    for m in ("fluvial", "flash_flood", "coastal", "snowmelt_ice_jam"):                # 250 m only, labelled (§6)
        assert out[m]["record"]["scale_label"] == R.NEIGHBOURHOOD and out[m]["record"]["record_30m"]["url"]
    assert out["coastal"]["status"] == "not_applicable" and out["debris_flow_glof"]["status"] == "not_applicable"
    assert "unavailable at 30 m" in out["embankment_dam_breach"]["reason"]                   # its 30 m record
    assert "Ice jam: validated_baseline" in out["snowmelt_ice_jam"]["also"]                # its v3 record
    assert out["snowmelt_ice_jam"]["validation_status"] == "validated"                     # its v2.1 record
    assert out["snowmelt_ice_jam"]["method"] == A.METHOD["snowmelt_v21"]
    assert "results_v21/snowmelt.json" in out["snowmelt_ice_jam"]["record"]["url"]
    C.check_result({"model_version": MV, "outputs": {"susceptibility": out}})


def test_baseline_types_rank_lower_ground_first(land):
    o = A.by_elevation(BBOX, 250.0)
    v = o["value"]
    assert 0 < v["top10_cells"] <= 0.10 * v["cells"] and v["top25_cells"] <= 0.25 * v["cells"]
    from PIL import Image
    im = np.array(Image.open(io.BytesIO(base64.b64decode(o["map"]["png"].split(",")[1]))))
    assert tuple(im[-3, 250]) == A.COLOURS[A.TOP10] and tuple(im[3, 250]) == A.COLOURS[A.REST]     # south is lowest


def test_missing_elevation_is_no_data_and_too_few_cells_is_no_ranking():
    s = np.arange(100.0).reshape(10, 10)
    s[0, :5] = np.nan
    c = A.rank(s, np.ones((10, 10), bool))
    assert (c[0, :5] == 0).all() and (c == A.TOP10).sum() == 9 and c[9, 9] == A.TOP10
    with pytest.raises(A.Missing):
        A.rank(np.full((10, 10), np.nan), np.ones((10, 10), bool))
    with pytest.raises(A.Missing):
        A.rank(np.zeros((10, 10)), np.ones((10, 10), bool))


def test_a_tie_is_never_promoted():
    s = np.r_[np.full(30, 5.0), np.arange(70) / 100.0].reshape(10, 10)
    c = A.rank(s, np.ones((10, 10), bool))
    assert (c == A.TOP10).sum() == 0 and (c >= A.TOP25).sum() == 0


def test_a_failed_stage_is_unavailable_never_a_value(land):
    out = A.outputs(BBOX, MV, lambda k, f: {"status": "timeout"})
    assert all(o["value"] is None and o["validation_status"] == "unavailable" for o in out.values())
    out = A.outputs(BBOX, MV, lambda k, f: {"status": "failed", "error": "secret /Users/x"})
    assert "secret" not in json.dumps(out)


def test_a_record_that_fails_its_hash_ships_nothing(tmp_path, land):
    rec = json.load(open(os.path.join(R.RESULTS_DIR, "fluvial.json")))
    (tmp_path / "fluvial.json").write_text(json.dumps(dict(rec, reason="edited")))
    out = A.outputs(BBOX, MV, stage, str(tmp_path))
    assert all(o["value"] is None for o in out.values())


def test_stored_results_are_served_only_under_the_record_that_made_them(land):
    out = A.outputs(BBOX, MV, stage)
    res = {"model_version": MV, "outputs": {"susceptibility": json.loads(json.dumps(out))}}
    assert R.withdraw(res)["outputs"]["susceptibility"]["fluvial"]["value"] is not None
    res["outputs"]["susceptibility"]["fluvial"]["record"]["result_sha256"] = "0" * 64
    o = R.withdraw(res)["outputs"]["susceptibility"]["fluvial"]
    assert o["value"] is None and o["validation_status"] == "unavailable"


def test_the_pipeline_serves_the_areas_floods(land):
    d = {**S.deps(), "flood_area": lambda bbox, mv, st: A.outputs(bbox, mv, st)}
    r, _ = S.run(deps=d)
    o = r["outputs"]["susceptibility"]
    assert o["fluvial"]["validation_status"] == "validated" and o["fluvial"]["spatial"] is True
    assert o["fluvial"]["method"] == A.METHOD["fluvial_v2"] and "results_v2" in o["fluvial"]["record"]["url"]
    assert o["embankment_dam_breach"]["value"] is None


def test_the_model_without_lightgbm_is_the_frozen_model():
    from validation.methods import waterlogging as F
    try:
        model = F.load()
    except Exception:               # noqa: BLE001
        pytest.skip("LightGBM or scikit-learn is not installed")
    m = W.load_model()
    assert m["feats"] == list(model["feats"]) and float(m["lambda"]) == 1.0
    rng = np.random.default_rng(0)
    X = rng.normal(size=(4000, len(m["feats"]))) * rng.lognormal(0, 3, len(m["feats"]))
    X[rng.random(X.shape) < 0.002] = np.nan
    for f in F.STRUCTURAL:
        X[rng.random(4000) < 0.5, m["feats"].index(f)] = np.nan
    a = F.candidate({"X": X, "F": list(m["feats"]), "ev": {}}, model)
    b = W.score({f: X[:, k] for k, f in enumerate(m["feats"])}, m)
    assert np.array_equal(np.isfinite(a), np.isfinite(b)) and np.nanmax(np.abs(a - b)) < 1e-6
    assert W.STRUCTURAL == F.STRUCTURAL and W.FROZEN_SHA == F.MODEL_SHA


def test_a_feature_missing_everywhere_is_no_waterlogging_score():
    m = W.load_model()
    cols = {f: np.random.default_rng(1).normal(size=50) for f in m["feats"]}
    cols["wl_canal_dist_m"] = np.full(50, np.nan)
    with pytest.raises(W.Missing, match="wl_canal_dist_m"):
        W.score(cols, m)


def test_a_failed_canal_lookup_is_not_no_canals(monkeypatch):
    import vector.sources as V
    monkeypatch.setattr(V, "_fetch_clause", lambda *a, **k: None)
    with pytest.raises(W.Missing, match="look-up failed"):
        W.osm(W.CANAL_CLAUSE, (0, 0, 1, 1), "canals")


def test_the_sea_level_table_is_twenty_years_and_a_gap_is_missing(monkeypatch):
    x, y, v = A.sea_levels()
    assert len(x) == 43119 and np.nanmin(v) > 0
    assert 1.0 < A.sea_level(-90.0, 29.2)["level_m"] < 10.0          # the Mississippi delta
    monkeypatch.setattr(A, "sea_levels", lambda: (np.array([0.0]), np.array([0.0]), np.array([np.nan])))
    with pytest.raises(A.Missing):
        A.sea_level(0.0, 0.0)


def test_coastal_ships_the_tested_method(monkeypatch):
    from validation import inputs as I

    def terrain(g):
        H, WW = g["shape"]
        z = np.tile(np.linspace(-2, 30, WW), (H, 1))
        land = np.ones((H, WW), bool)
        land[:, :5] = False
        return {"elevation_m": np.where(land, z, np.nan), "land": land}
    monkeypatch.setattr(I, "terrain", terrain)
    monkeypatch.setattr(I, "jrc", lambda g: np.zeros(g["shape"]))
    o = A.coastal(BBOX)
    assert o["value"]["kind"] == "ranking" and "GTSM" in o["method"] and o["event"]["level_m"] > 0


def test_glof_volumes_and_scenario(monkeypatch):
    gya = [k for k in A.lakes() if k["name"] == "Gya lake"][0]
    assert A.lake_volume(gya) == (530000.0, "published flood volume (GLOF v4.2)")
    assert A.lake_volume({"v0_m3": None, "area_m2": None})[0] is None
    from validation import inputs as I
    k = {"name": "L", "country": "x", "lon": 77.60, "lat": 33.62, "v0_m3": 5e5, "area_m2": None}
    none = dict(k, v0_m3=None, name="N")

    def pixels(img, g, label):                                # a valley that runs east
        H, WW = g["shape"]
        return {"e": 5000.0 - np.arange(WW) * 2.0 + np.abs(np.arange(H)[:, None] - H // 2) * 5.0}

    class Img:
        def __getattr__(self, n):
            return lambda *a, **q: self
    monkeypatch.setattr(I, "pixels", pixels)
    monkeypatch.setattr(I, "fabdem", lambda: Img())
    monkeypatch.setattr(A, "lakes", lambda: [k, none])
    o = A.glof((77.615, 33.615, 77.63, 33.625))
    assert o["value"]["lakes"] == 1 and o["value"]["cells"] > 0 and o["lakes_without_volume"] == ["N"]
    monkeypatch.setattr(A, "lakes", lambda: [none])
    with pytest.raises(A.Missing, match="no published volume"):
        A.glof((77.615, 33.615, 77.63, 33.625))


def test_the_map_is_only_sent_with_a_passed_type():
    js = """
import { floodRows, floodSummary } from './web/src/lib/flood.js'
const rec = {type: 'fluvial', outcome: 'validated_baseline', n_events: 20, means: {candidate: .8, baseline: .82}, url: 'u', reason: 'r'}
const ok = {value: {kind: 'ranking', cells: 64, cell_m: 250}, status: 'available', validation_status: 'validated_baseline',
  record: rec, map: {png: 'x'}, data_sources: ['s'], method: 'm'}
const out = floodRows({fluvial: ok, coastal: {...ok, validation_status: 'unvalidated'}, pluvial: {...ok, record: null},
  compound: {value: null, status: 'unavailable', validation_status: 'unavailable', reason: 'why', data_sources: ['none: x']},
  tsunami: {offered: false}})
console.log(JSON.stringify([out.map((r) => [r.key, r.available, r.mapped, r.reason]), out[0].recordText, floodSummary({fluvial: ok})]))
"""
    p = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, cwd=ROOT)
    assert p.returncode == 0, p.stderr
    rows, text, summary = json.loads(p.stdout)
    assert [r[:3] for r in rows] == [["fluvial", True, True], ["coastal", False, False], ["pluvial", False, False],
                                     ["compound", False, False]]
    assert rows[3][3] == "why" and "0.82" in text and "not a forecast" in summary


def test_reads_started_early_are_used_once_and_their_failure_is_kept(monkeypatch):
    calls = []

    def score(*a):
        calls.append(a)
        raise W.Missing("input not available here: x")
    monkeypatch.setattr(W, "area_score", score)
    A.prefetch(BBOX)
    with pytest.raises(A.Missing, match="input not available here: x"):
        A.waterlogging(BBOX)
    assert len(calls) == 1 and tuple(BBOX) not in A._STARTED
    with pytest.raises(A.Missing):
        A.waterlogging(BBOX)
    assert len(calls) == 2


def test_no_reads_start_without_a_passed_record(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "area_score", lambda *a: 1 / 0)
    A.prefetch(BBOX, str(tmp_path))
    assert tuple(BBOX) not in A._STARTED


def test_waterlogging_is_never_computed_now_it_is_unavailable_at_30m(land):
    out = A.outputs(BBOX, MV, stage)
    assert out["waterlogging"]["validation_status"] == "unavailable" and out["waterlogging"]["value"] is None
    assert R.is_v30m(R.load("waterlogging")) and "unavailable at 30 m" in out["waterlogging"]["reason"]


def test_the_late_type_is_pending_until_change_is_over(land, monkeypatch):
    # Waterlogging is the late type (analysis/run.py). It is unavailable at 30 m, so it is never computed in the app;
    # to keep this path tested, the test reads its earlier (passed) record.
    orig = R.load
    monkeypatch.setattr(R, "load", lambda t, root=None, v2=True: orig(t, root, v2 and t != "waterlogging"))
    seen = []
    d = {**S.deps(), "flood_area": lambda bbox, mv, st: A.outputs(bbox, mv, st)}
    r, _ = S.run(deps=d, progress=lambda e: seen.append(e))
    groups = [e["outputs"]["susceptibility"]["waterlogging"]["reason"] for e in seen if "susceptibility" in e.get("outputs", {})]
    assert groups[0] == "still being computed" and "look-up failed" in groups[-1]
    assert "look-up failed" in r["outputs"]["susceptibility"]["waterlogging"]["reason"]
    assert sum(e.get("stage") == "flood:fluvial" and e["status"] == "ok" for e in seen) == 1
