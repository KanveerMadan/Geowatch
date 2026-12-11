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
from analysis import flood_display as D
from analysis import flood_records as R
from susceptibility import waterlogging_r3 as W
from tests import analysis_synth as S
from validation import grid as G
from validation.v30mb import statics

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
    monkeypatch.setattr(W, "area_score", lambda *a, **k: (_ for _ in ()).throw(W.Missing("the OpenStreetMap look-up failed (canals)")))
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
    from validation.v30mb import area as VB

    def v30mb(ty, bbox, year=None, root=None, imerg_point=None):     # the part B methods without Earth Engine
        if ty == "coastal":
            raise VB.Missing("no cell of the box has every input")
        g, sc, ok = v30(ty, bbox)
        return g, sc, ok, sc
    monkeypatch.setattr(VB, "area_score", v30mb)
    monkeypatch.setattr(A, "sea_near", lambda bbox: False)
    from analysis import flood_context as X
    monkeypatch.setattr(X, "dam", lambda bbox: None)
    monkeypatch.setattr(X, "tsunami", lambda bbox, terrain: X.TSUNAMI_TEXT)
    monkeypatch.setattr(D, "SOURCES", {"all": lambda bbox: dict(PLACE)})
    monkeypatch.setattr(D, "window", lambda bbox: window(bbox, terrain))


# Facts every type but coastal and glacial lake fits (contradictory on purpose: one place can't be both).
PLACE = {"river_km": 0.0, "osm_river_km": 0.1, "river_name": "Mithi", "wet_share": 0.3, "slope_deg": 1.0,
         "lowest_m": 3.0, "built_share": 0.6, "relief_m": 500.0, "stream_upa_km2": 50.0, "heavy_rain_days": 4.0,
         "snow_months": 3.0, "coldest_month_c": -6.0, "coast_km": 40.0, "lake_km": None, "lake_reach_km": 22.7}


def window(bbox, terrain):
    """Part B's 8 km window with the fixture's terrain, and a river running east just south of the area's centre."""
    from validation.v21 import features as F21
    from validation.v30mb import protocol as PB
    w, s, e, n = bbox
    win, _, _ = F21.fine_grid(G.box_grid((w + e) / 2, (s + n) / 2, PB.BOX_SIDE_M, PB.CELL_M))
    z = terrain(win)["elevation_m"]
    upa = np.zeros(z.shape)
    upa[z.shape[0] // 2 + 10] = 1000.0
    return {"grid": win, "dem": z, "upa": upa, "fill": z, "slope": np.zeros(z.shape), "jrc": np.zeros(z.shape)}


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
    for d in (R.v2_dir(), R.v21_dir(), R.v3_dir(), R.v30m_dir(), R.v30mb_dir()):
        for f in sorted(os.listdir(d)):
            rec = json.load(open(os.path.join(d, f)))
            assert R.record_sha256(rec) == E.content_sha(rec) == rec["result_sha256"], f
    for t in R.V30M_TYPES:                                     # FLOOD_30M_PLAN.md §6 decides what the app reads
        r30, before, rb = R.load_30m(t), _earlier(t), R.load_30mb(t)
        if rb is not None and rb["outcome"] in ("validated", "validated_baseline"):
            assert R.load(t) == rb
        elif r30["outcome"] in ("validated", "validated_baseline"):
            assert R.load(t) == r30
        elif t in R.FALLBACK and before and before["outcome"] in ("validated", "validated_baseline"):
            assert R.load(t) == before and R.summary(before)["record_30m"]["result_sha256"] == r30["result_sha256"]
        else:
            assert R.load(t) == r30


def test_a_validated_v2_record_replaces_v1_and_links_itself():
    assert R.is_v30mb(R.load("fluvial"))                       # part B passed, so it comes first
    rec = _earlier("fluvial")
    assert rec["protocol"] == "FLOOD_V2_PLAN.md" and rec["outcome"] == "validated"
    sm = R.summary(rec)
    assert "results_v2/fluvial.json" in sm["url"] and set(sm["means"]) == {"candidate", "baseline"}
    assert R.load("fluvial", v2=False)["outcome"] == "validated_baseline"            # v1 is unchanged
    assert _earlier("flash_flood")["outcome"] == "validated_baseline" and not R.is_v2(_earlier("flash_flood"))
    rain = R.load("pluvial")                                                         # passed at 30 m
    assert R.is_v30m(rain) and rain["outcome"] == "validated" and "record_30m" not in R.summary(rain)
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


def test_only_passed_types_have_a_value_and_each_carries_its_record(land):
    out = A.outputs(BBOX, MV, stage)
    assert set(out) == {t["module"] for t in C.FLOOD_TAXONOMY.values()} | {"ice_jam"}
    for m, o in out.items():
        rec = None if m in R.CONTEXT else R.load(R.record_name(m))
        passed = rec is not None and rec["outcome"] != "unavailable"
        if o["value"] is not None:
            assert passed and o["validation_status"] == rec["outcome"]
            assert o["record"]["result_sha256"] == rec["result_sha256"] and o["method"] and o["map"]["png"]
        else:
            assert o["validation_status"] == "unavailable" and o["reason"]
    assert {m for m, o in out.items() if o["value"]} == {"fluvial", "pluvial", "flash_flood", "snowmelt_ice_jam", "ice_jam"}
    assert "look-up failed" in out["waterlogging"]["reason"] and "map" not in out["waterlogging"]
    assert out["waterlogging"]["record"]["record_30m"]["url"].endswith("results_30m/waterlogging.json")
    # M2: validated at 30 m, ships plain elevation at 30 m (owner decision); the record is unchanged
    assert out["pluvial"]["method"] == A.METHOD["elevation"].format(cell=30.0)
    assert out["pluvial"]["validation_status"] == "validated" and out["pluvial"]["value"]["cell_m"] == 30.0
    for o in out.values():                                    # no testing wording is sent to the app
        assert "also" not in o and not {"strength", "ship_note", "scale_label"} & set(o.get("record") or {})
    assert "ships" not in out["debris_flow_glof"]["record"]
    for m in ("fluvial", "flash_flood", "coastal"):                                    # part B passed: 30 m
        assert "record_30m" not in out[m]["record"]
        assert out[m]["record"]["url"].endswith(f"results_30m_b/{m}.json")
    assert out["fluvial"]["method"] == A.METHOD["fluvial_30mb_baseline"] and out["fluvial"]["value"]["cell_m"] == 30.0
    assert out["fluvial"]["record"]["ships"] == "baseline"
    assert out["flash_flood"]["method"] == A.METHOD["flash_flood_30mb_model"]
    assert out["coastal"]["reason"] == "it doesn't fit this place" and out["coastal"]["place"]["fits"] is False
    assert out["snowmelt_ice_jam"]["record"]["record_30m"]["url"]
    assert out["coastal"]["status"] == "not_applicable" and out["debris_flow_glof"]["status"] == "not_applicable"
    assert out["embankment_dam_breach"]["context"] is None and out["tsunami"]["context"].endswith("not assessed here.")
    assert out["tsunami"]["value"] is None and out["tsunami"]["offered"] is False
    assert out["snowmelt_ice_jam"]["validation_status"] == "validated"                     # its v2.1 record
    # M8: the model beat elevation on 4 of 8 test events, not a strict majority, so elevation ships at 250 m
    assert out["snowmelt_ice_jam"]["method"] == A.METHOD["elevation"].format(cell=250.0)
    assert out["snowmelt_ice_jam"]["value"]["cell_m"] == 250.0 and out["snowmelt_ice_jam"]["record"]["ships"] == "baseline"
    assert "results_v21/snowmelt.json" in out["snowmelt_ice_jam"]["record"]["url"]
    C.check_result({"model_version": MV, "outputs": {"susceptibility": out}})


def _monotone(cls, score, ok):
    """Every cell at a higher level has a strictly higher score than every cell at a lower one."""
    for lo, hi in ((D.NONE, D.CAN), (D.CAN, D.FIRST)):
        a, b = score[ok & (cls == lo)], score[ok & (cls >= hi)]
        if a.size and b.size:
            assert a.max() < b.min()


def test_levels_keep_the_validated_order():
    rng = np.random.default_rng(0)
    for _ in range(200):
        score = np.round(rng.normal(size=(12, 12)), 1)            # ties on purpose
        want = rng.choice([0.0, 1.0, 2.0, np.nan], size=(12, 12))
        ok = rng.random((12, 12)) > 0.1
        cls = D.levels(score, want, ok)
        assert not cls[~ok].any()
        _monotone(cls, score, ok)


def test_levels_follow_the_physical_measure_where_the_order_allows():
    score = -np.arange(100.0).reshape(10, 10)                    # row 0 lowest ground: floods first
    want = np.zeros((10, 10))
    want[:2], want[2:4] = D.FIRST, D.CAN
    cls = D.levels(score, want, np.ones((10, 10), bool))
    assert (cls[:2] == D.FIRST).all() and (cls[2:4] == D.CAN).all() and not cls[4:].any()
    score[0, 0] = np.nan                                          # no score: no level
    assert D.levels(score, want, np.ones((10, 10), bool))[0, 0] == D.NONE
    assert not D.levels(np.zeros((10, 10)), want, np.ones((10, 10), bool)).any()    # a tie is never split


def test_a_hilltop_shows_no_red(land, monkeypatch):
    """No river or stream near a hill: its lowest ground still ranks first, but nothing reaches a level."""
    def hill(bbox, terrain):
        w = window(bbox, terrain)
        H, WW = w["dem"].shape
        r, c = np.ogrid[:H, :WW]
        z = 1500.0 - 0.5 * np.hypot(r - H / 2, c - WW / 2)
        return dict(w, dem=z, fill=z, upa=np.full(z.shape, 0.5), slope=np.full(z.shape, 20.0))
    from validation import inputs as I
    monkeypatch.setattr(D, "window", lambda bbox: hill(bbox, I.terrain))
    for m in ("fluvial", "flash_flood", "pluvial", "waterlogging", "snowmelt_ice_jam", "ice_jam"):
        o = A.by_elevation(BBOX, 30.0, module=m)
        assert o["value"]["first_cells"] == 0 and (o["_cls"] != D.FIRST).all(), m


def test_a_coarse_cell_takes_the_highest_level_in_it(land, monkeypatch):
    """At 250 m a cell's centre misses a 30 m river strip in a steep valley; the cells holding it still flood first."""
    def gorge(bbox, terrain):
        w = window(bbox, terrain)
        H, WW = w["dem"].shape
        z = 3.0 * np.abs(np.arange(H) - (H // 2 + 10))[:, None] + np.zeros((1, WW))
        return dict(w, dem=z, fill=z)
    from validation import inputs as I
    monkeypatch.setattr(D, "window", lambda bbox: gorge(bbox, I.terrain))
    w, s, e, n = BBOX
    g = G.box_grid((w + e) / 2, (s + n) / 2, 2000, 250)
    lv = D.want("snowmelt_ice_jam", g, BBOX)
    assert (lv == D.FIRST).any(axis=1).sum() == 1 and (lv == D.FIRST).sum() == g["shape"][1]


def test_baseline_levels_keep_lower_ground_first(land):
    o = A.by_elevation(BBOX, 30.0, module="pluvial")
    g = o["_grid"]
    from validation import inputs as I
    _monotone(o["_cls"], -I.terrain(g)["elevation_m"], A.inside(g, BBOX))
    assert [x["label"] for x in o["map"]["legend"]] == ["Floods first", "Can flood"]


# Measured at Patna (25.6205 N, 85.17 E, 2 km2) on 11 Dec 2026.
PATNA = {"wet_share": 0.42, "stream_upa_km2": 723490.4, "slope_deg": 1.14, "lowest_m": 41.5, "built_share": 0.20,
         "relief_m": 20.2, "river_km": 0.0, "heavy_rain_days": 1.6, "snow_months": 0, "coldest_month_c": 16.4,
         "osm_river_km": 0.0, "river_name": "Ganges", "coast_km": 449.17, "lake_km": None, "lake_reach_km": 22.7}


def test_patna_fits_river_first_and_not_snowmelt_flash_or_ice_jam():
    t = D.fits(PATNA)
    assert not t["snowmelt_ice_jam"]["fits"] and not t["flash_flood"]["fits"] and not t["ice_jam"]["fits"]
    assert not t["coastal"]["fits"] and not t["debris_flow_glof"]["fits"]
    assert D.ranked(t) == ["fluvial", "waterlogging", "pluvial"]


def test_a_missing_fact_is_never_evidence():
    t = D.fits({})
    assert not any(v["fits"] for v in t.values())
    assert D.fits(dict(PATNA, osm_river_km=None))["fluvial"]["fits"]          # MERIT still finds the river


def test_one_failed_source_never_fails_the_panel(land, monkeypatch):
    def down(bbox):
        raise RuntimeError("Overpass is down")
    monkeypatch.setattr(D, "SOURCES", {"terrain": lambda bbox: {k: PLACE[k] for k in PLACE if k != "osm_river_km"},
                                       "rivers": down})
    st = {}

    def staged(key, fn):
        st[key] = stage(key, fn)
        return st[key]
    out = A.outputs(BBOX, MV, staged)
    assert st["flood:relevance"]["status"] == "ok" and st["flood:relevance"]["value"]["facts"]["missing"] == ["rivers"]
    assert out["fluvial"]["value"] is not None and out["fluvial"]["place"]["rank"] >= 1
    monkeypatch.setattr(D, "SOURCES", {"all": down})                       # nothing known: nothing fits, nothing fails
    out = A.outputs(BBOX, MV, stage)
    assert all(o["value"] is None for o in out.values())
    assert all(o.get("place") is None or not o["place"]["fits"] for o in out.values())
    monkeypatch.setattr(D, "SOURCES", {"terrain": down, "climate": lambda bbox: {"heavy_rain_days": 3.0, "snow_months": 0,
                                                                                "coldest_month_c": 15.0}})
    out = A.outputs(BBOX, MV, stage)                   # a check whose source failed says so; it never says "no"
    assert out["fluvial"]["status"] == "unavailable" and out["fluvial"]["reason"] == "the place could not be checked"
    assert out["snowmelt_ice_jam"]["reason"] == "it doesn't fit this place"


def test_the_panel_ranks_merges_and_says_where(land):
    out = A.outputs(BBOX, MV, stage)
    ranks = {m: o["place"]["rank"] for m, o in out.items() if (o.get("place") or {}).get("rank")}
    assert sorted(ranks.values()) == list(range(1, len(ranks) + 1)) and set(ranks) <= {m for m, o in out.items() if o["value"]}
    assert all(out[m]["value"]["first_cells"] + out[m]["value"]["can_cells"] > 0 for m in ranks)
    # snowmelt and ice jam ship the same method on the same cells: one map
    assert "ice_jam" in out["snowmelt_ice_jam"]["same_map_as"] and "snowmelt_ice_jam" in out["ice_jam"]["same_map_as"]
    for m in ranks:
        assert out[m]["where"] is None or out[m]["where"].startswith(("Floods first: ", "Can flood: "))
        assert not {"_cls", "_grid", "_px"} & set(out[m])


def test_where_names_the_strip_between_the_river_and_a_road():
    import shapely
    g = G.box_grid(85.17, 25.62, 2000, 30)
    H, W = g["shape"]
    cls = np.zeros((H, W), np.uint8)
    cls[-5:] = D.WATER                                            # the river along the south
    cls[-9:-5] = D.FIRST
    lon, lat = G.cell_lonlat(g)
    bbox = (float(lon.min()), float(lat.min()), float(lon.max()), float(lat.max()))
    from pyproj import Transformer
    f = Transformer.from_crs(4326, g["crs"], always_xy=True).transform
    x0, y0 = f(float(lon.min()), float(lat[-10, 0]))
    x1, y1 = f(float(lon.max()), float(lat[-10, 0]))
    roads = {"crs": g["crs"], "ways": [("Ganga Path", shapely.LineString([(x0, y0), (x1, y1)]))]}
    assert D.where(cls, g, bbox, "Ganges", roads) == "Floods first: the strip between the Ganges and Ganga Path."
    assert D.where(cls, g, bbox) == "Floods first: the strip along the river."
    cls[cls == D.WATER] = D.NONE
    assert D.where(cls, g, bbox) == "Floods first: the south side of the area."
    assert D.where(np.zeros((H, W), np.uint8), g, bbox) is None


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
    d = {**S.deps(), "flood_area": lambda bbox, mv, st, roads: A.outputs(bbox, mv, st, roads=roads)}
    r, _ = S.run(deps=d)
    o = r["outputs"]["susceptibility"]
    assert o["fluvial"]["validation_status"] == "validated" and o["fluvial"]["spatial"] is True
    assert o["fluvial"]["method"] == A.METHOD["fluvial_30mb_baseline"] and "results_30m_b" in o["fluvial"]["record"]["url"]
    assert o["embankment_dam_breach"]["value"] is None


def test_an_openstreetmap_outage_skips_only_what_reads_it(land, monkeypatch):
    """The dam note's look-up and M3's canals fail (Overpass down): the other types and the tsunami note still come
    through, and only the dam note's stage fails."""
    from analysis import flood_context as X

    def no_osm(bbox):
        raise A.Missing("the OpenStreetMap look-up failed (dams)")
    monkeypatch.setattr(X, "dam", no_osm)
    st = {}

    def staged(key, fn):
        st[key] = stage(key, fn)
        return st[key]
    o = A.outputs(BBOX, MV, staged)
    assert st["flood:context:embankment_dam_breach"]["status"] == "failed"
    assert all(v["status"] == "ok" for k, v in st.items() if k != "flood:context:embankment_dam_breach")
    assert o["fluvial"]["value"] is not None and o["pluvial"]["value"] is not None
    assert "look-up failed" in o["waterlogging"]["reason"]
    assert o["tsunami"]["context"] == X.TSUNAMI_TEXT
    assert o["embankment_dam_breach"]["reason"].endswith("it could not be checked here")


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
    monkeypatch.setattr(D, "want", lambda m, g, bbox: np.zeros(g["shape"]))
    monkeypatch.setattr(D, "water", lambda g, bbox: (np.zeros(g["shape"], bool), False))
    o = A.coastal(BBOX)
    assert o["value"]["kind"] == "levels" and "GTSM" in o["method"] and o["event"]["level_m"] > 0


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
    monkeypatch.setattr(D, "water", lambda g, bbox: (np.zeros(g["shape"], bool), False))
    o = A.glof((77.615, 33.615, 77.63, 33.625))
    assert o["value"]["lakes"] == 1 and o["value"]["cells"] > 0 and o["lakes_without_volume"] == ["N"]
    monkeypatch.setattr(A, "lakes", lambda: [none])
    with pytest.raises(A.Missing, match="no published volume"):
        A.glof((77.615, 33.615, 77.63, 33.625))


def test_the_map_is_only_sent_with_a_passed_type():
    js = """
import { floodOptions, floodSummary } from './web/src/lib/flood.js'
const rec = {type: 'fluvial', outcome: 'validated_baseline', n_events: 20, means: {candidate: .8, baseline: .82}, url: 'u', reason: 'r'}
const place = {fits: true, strength: 1, rank: 1, facts: {}}
const ok = {value: {kind: 'levels', cells: 64, cell_m: 250}, status: 'available', validation_status: 'validated_baseline',
  record: rec, map: {png: 'x'}, data_sources: ['s'], method: 'm', place}
const out = floodOptions({fluvial: ok, coastal: {...ok, validation_status: 'unvalidated'}, pluvial: {...ok, place: {...place, fits: false}},
  waterlogging: {...ok, place: {...place, rank: undefined}},
  debris_flow_glof: {value: null, status: 'unavailable', validation_status: 'unavailable', reason: 'why', data_sources: ['none: x']},
  tsunami: {offered: false}})
console.log(JSON.stringify([out.map((r) => r.key), JSON.stringify(out), floodSummary({fluvial: ok})]))
"""
    p = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, cwd=ROOT)
    assert p.returncode == 0, p.stderr
    keys, text, summary = json.loads(p.stdout)
    assert keys == ["fluvial"] and summary == "Main flood risk here: river."
    assert not any(w in text for w in ("0.82", "AUC", "\"u\""))                   # no record numbers or links


def test_reads_started_early_are_used_once_and_their_failure_is_kept(monkeypatch):
    calls = []

    def score(lon, lat, rain=None):
        calls.append(rain())
        raise W.Missing("input not available here: x")
    monkeypatch.setattr(W, "area_score", score)
    monkeypatch.setattr(W, "rain_reads", lambda lon, lat: ({"date": "2020-09-29"}, "rain layers"))
    monkeypatch.setattr(statics, "imerg_point", lambda lon, lat: 12.5)
    A.prefetch(BBOX)
    with pytest.raises(A.Missing, match="input not available here: x"):
        A.waterlogging(BBOX)
    assert calls == [({"date": "2020-09-29"}, "rain layers")]
    assert not {("waterlogging", tuple(BBOX)), ("waterlogging_rain", tuple(BBOX))} & set(A._STARTED)
    assert A._take(("imerg", tuple(BBOX)), lambda *a: 1 / 0, 0, 0) == 12.5
    with pytest.raises(A.Missing):
        A.waterlogging(BBOX)
    assert len(calls) == 2


def test_no_reads_start_without_a_passed_record(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "area_score", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(W, "rain_reads", lambda *a: 1 / 0)
    A.prefetch(BBOX, str(tmp_path))
    assert not any(k[1] == tuple(BBOX) for k in A._STARTED)


def test_waterlogging_ships_its_first_record_while_its_30m_record_is_unavailable(land, monkeypatch):
    rec = R.load("waterlogging")
    assert rec == R.load("waterlogging", v2=False) and rec["outcome"] == "validated"
    assert R.load_30m("waterlogging")["outcome"] == "unavailable" and R.ships(rec) == "model"
    sm = R.summary(rec)
    assert sm["url"].endswith("flood-final-results/results/waterlogging.json") and sm["record_30m"]["url"]
    called = []
    monkeypatch.setitem(A.CANDIDATE, "waterlogging", lambda bbox: called.append(bbox) or A.by_elevation(bbox, 30.0))
    out = A.outputs(BBOX, MV, stage)
    assert called and out["waterlogging"]["validation_status"] == "validated"


def test_the_late_type_is_pending_until_change_is_over(land, monkeypatch):
    # Waterlogging is the late type (analysis/run.py).
    seen = []
    d = {**S.deps(), "flood_area": lambda bbox, mv, st, roads: A.outputs(bbox, mv, st, roads=roads)}
    r, _ = S.run(deps=d, progress=lambda e: seen.append(e))
    groups = [e["outputs"]["susceptibility"]["waterlogging"]["reason"] for e in seen if "susceptibility" in e.get("outputs", {})]
    assert groups[0] == "still being computed" and "look-up failed" in groups[-1]
    assert "look-up failed" in r["outputs"]["susceptibility"]["waterlogging"]["reason"]
    assert sum(e.get("stage") == "flood:fluvial" and e["status"] == "ok" for e in seen) == 1


def _signed(rec):
    rec = {k: v for k, v in rec.items() if k != "result_sha256"}
    return dict(rec, result_sha256=R.record_sha256(rec))


def _part_b(tmp_path, ty, **kw):
    import shutil
    for d in ("results", "results_v2", "results_v21", "results_v3", "results_30m"):
        shutil.copytree(os.path.join(os.path.dirname(R.RESULTS_DIR), d), tmp_path / d)
    (tmp_path / "results_30m_b").mkdir()
    ev = [{"event": f"e{i}", "method_auc": .8 + .01 * (i % 2), "baseline_auc": .805} for i in range(6)]
    rec = _signed({"type": ty, "protocol": R.V30MB_PROTOCOL, "outcome": "validated", "reason": "r", "n_events": 6,
                   "means": {"method": .805, "baseline": .79}, "events": ev, "ships": "baseline", **kw})
    (tmp_path / "results_30m_b" / f"{ty}.json").write_text(json.dumps(rec))
    return str(tmp_path / "results"), rec


def test_a_passed_part_b_record_moves_the_type_to_30m_and_ships_what_it_says(tmp_path, monkeypatch):
    root, rec = _part_b(tmp_path, "fluvial")
    assert R.load("fluvial", root) == rec and R.ships(rec) == "baseline"
    sm = R.summary(rec, root)
    assert sm["url"].endswith("results_30m_b/fluvial.json") and sm["ships"] == "baseline"
    assert sm["means"] == {"candidate": .805, "baseline": .79} and "record_30m" not in sm
    from validation.v30mb import area as VB
    seen = []

    def area_score(ty, bbox, year=None, root=None, name=None, imerg_point=None):
        from validation import grid as G
        g = G.box_grid(72.81, 19.01, 2000, 30)
        sc = np.arange(np.prod(g["shape"]), dtype=float).reshape(g["shape"])
        seen.append(ty)
        return g, sc, np.ones(sc.shape, bool), -sc
    monkeypatch.setattr(VB, "area_score", area_score)
    monkeypatch.setattr(D, "want", lambda m, g, bbox: np.zeros(g["shape"]))
    monkeypatch.setattr(D, "water", lambda g, bbox: (np.zeros(g["shape"], bool), False))
    o = A.compute("fluvial", rec, BBOX)
    assert seen == ["fluvial"] and o["method"] == A.METHOD["fluvial_30mb_baseline"] and o["value"]["cell_m"] == 30.0
    assert A.compute("fluvial", dict(rec, ships="model"), BBOX)["method"] == A.METHOD["fluvial_30mb_model"]


def test_a_failed_part_b_record_keeps_250m_and_links_itself(tmp_path):
    root, rec = _part_b(tmp_path, "coastal", outcome="unavailable", ships=None)
    shown = R.load("coastal", root)
    assert not R.is_v30mb(shown) and shown["outcome"] == "validated"
    sm = R.summary(shown, root)
    assert sm["record_30m"]["url"].endswith("results_30m_b/coastal.json")


def test_the_dam_note_follows_the_river_downstream():
    from analysis import flood_context as X
    g = X.window((10.0, 0.0, 10.01, 0.01), 5.0)
    H, W = g["shape"]
    d = np.full((H, W), 1.0)                          # everything flows east
    acc = np.tile(np.arange(W, dtype=float), (H, 1))
    t = g["transform"]
    acc[int((0.005 - t[5]) / t[4])] += 1000           # the river runs along the area's row
    west = (10.0 - 0.02, 0.005)                       # ~2.2 km west of the area, on the same row
    east = (10.03, 0.005)                             # downstream of the area
    hit = X.nearest_upstream([(*west, "GOODD"), (*east, "GOODD")], (10.0, 0.0, 10.01, 0.01), (g, d, acc))
    assert hit is not None and hit[1] == "GOODD" and 1.5 < hit[0] < 3.0
    assert X.nearest_upstream([(*east, "GOODD")], (10.0, 0.0, 10.01, 0.01), (g, d, acc)) is None
    assert X.DAM_TEXT.format(km=hit[0], name=hit[1]).startswith("A dam lies about 2 km upstream (GOODD).")
    assert t[0] == X.HS_PX


def test_the_tsunami_note_needs_runups_coast_and_low_ground(monkeypatch):
    from analysis import flood_context as X
    import ingestion.coastal as CO
    monkeypatch.setattr(X, "points", lambda name: (np.array([140.0]), np.array([38.0])))
    monkeypatch.setattr(CO, "get_coastline_context", lambda *a, **k: {"distance_km": 1.0})
    bbox = (141.0, 38.25, 141.02, 38.27)              # ~100 km from the run-up

    def terrain(z):
        def f(b):
            g = A.grid_for(b, 250.0)
            return g, {"elevation_m": np.full(g["shape"], z)}, np.ones(g["shape"], bool)
        return f
    assert X.tsunami(bbox, terrain(5.0)) == X.TSUNAMI_TEXT
    assert X.tsunami(bbox, terrain(25.0)) is None
    monkeypatch.setattr(CO, "get_coastline_context", lambda *a, **k: {"distance_km": None})
    assert X.tsunami(bbox, terrain(5.0)) is None
    monkeypatch.setattr(X, "points", lambda name: (np.array([100.0]), np.array([0.0])))
    assert X.tsunami(bbox, terrain(5.0)) is None
