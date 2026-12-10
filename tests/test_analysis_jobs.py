"""Phase 4: the job API. POST starts an analysis and returns a job id at once;
GET reports per-stage status and each output group as it is final.

    queued -> running -> per stage ok / failed / timeout -> complete
                       -> failed (the run itself raised)

The cache still applies: a stored area is a job born complete."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from analysis import contract as C
from analysis import jobs, store
from tests import analysis_synth as S

BBOX = S.BBOX
START, END = "2026-01-01", "2026-03-31"


def _runner(calls, **dep_overrides):
    from analysis.run import run_analysis

    def runner(bbox, window, **kw):
        calls.append(window)
        return run_analysis(bbox, window, deps=S.deps(**dep_overrides), **kw)
    return runner


def _submit(tmp_path, calls, executor=None, **dep):
    return jobs.submit(BBOX, START, END, name="synth", root=str(tmp_path), executor=executor,
                       producer=S.SynthProducer(), commit=S.COMMIT,
                       runner=_runner(calls, **dep))


def _wait(jid, until, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = jobs.get(jid)
        if until(j):
            return j
        time.sleep(0.02)
    raise AssertionError(f"job never reached the state; last: {jobs.get(jid)['status']}")


def _done(j):
    return j["status"] in ("complete", "failed", "cancelled")


def _hang_forever(*args, **kwargs):
    time.sleep(30)


def _quota_error(*args, **kwargs):
    raise RuntimeError("429 Quota exceeded")


def test_lifecycle_queued_running_stages_partial_complete(tmp_path):
    gate, entered = threading.Event(), threading.Event()

    def held_change(layer, epochs):
        entered.set()
        gate.wait(30)
        return S.fake_change(layer, epochs)

    pool = ThreadPoolExecutor(1)
    calls = []
    first = _submit(tmp_path, calls, executor=pool, run_change=held_change)
    assert first["status"] in ("queued", "running") and jobs.valid_id(first["job_id"])
    assert entered.wait(30)
    # A second job behind it in the one-worker pool waits, queued.
    second = jobs.submit((BBOX[0], BBOX[1], BBOX[2], BBOX[3] + 1e-4), START, END, name="synth",
                         root=str(tmp_path), executor=pool, producer=S.SynthProducer(),
                         commit=S.COMMIT, runner=_runner([]))
    assert jobs.get(second["job_id"])["status"] == "queued"

    # Output groups that don't wait on change are served while it runs, in contract shape.
    mid = _wait(first["job_id"], lambda j: {"fractions", "observability", "susceptibility"} <= set(j["partial"]))
    assert mid["status"] == "running" and mid["result"] is None
    assert mid["stages"]["road_layer"]["status"] == "ok"
    assert mid["stages"]["s2_composite"]["status"] == "ok"
    assert mid["stages"]["change"]["status"] == "running"
    assert "change" not in mid["partial"]
    for f in mid["partial"]["fractions"].values():
        C.check_output(f)

    gate.set()
    done = _wait(first["job_id"], _done)
    assert done["status"] == "complete" and done["stored"] and not done["cached"]
    assert store.valid_id(done["result_id"]) and done["result"]["result_id"] == done["result_id"]
    assert all(s["status"] == "ok" for s in done["stages"].values())
    C.check_result(done["result"])
    assert _wait(second["job_id"], _done)["status"] == "complete"
    pool.shutdown()


def test_same_request_while_running_attaches_to_the_running_job(tmp_path):
    gate = threading.Event()

    def held_change(layer, epochs):
        gate.wait(30)
        return S.fake_change(layer, epochs)

    calls = []
    a = _submit(tmp_path, calls, run_change=held_change)
    b = jobs.submit(BBOX, START, END, name="other_label", root=str(tmp_path),
                    producer=S.SynthProducer(), commit=S.COMMIT, runner=_runner(calls))
    assert b["job_id"] == a["job_id"]
    gate.set()
    _wait(a["job_id"], _done)
    assert len(calls) == 1


def test_cached_area_is_a_job_born_complete(tmp_path):
    calls = []
    a = _wait(_submit(tmp_path, calls)["job_id"], _done)
    b = _submit(tmp_path, calls)
    assert len(calls) == 1                                   # no second run
    assert b["status"] == "complete" and b["cached"] and b["result_id"] == a["result_id"]
    assert b["result"]["result_id"] == a["result_id"]


def test_failed_stage_completes_unstored(tmp_path):
    def broken(*a):
        raise ConnectionError("down")
    j = _wait(_submit(tmp_path, [], fetch_cause_counts=broken)["job_id"], _done)
    assert j["status"] == "complete" and j["stored"] is False and j["result_id"] is None
    assert j["stages"]["observability"]["status"] == "failed"
    assert j["not_stored_because"] == {"observability": "failed"}


def test_timed_out_stage_is_its_own_status(tmp_path, monkeypatch):
    from analysis import stages
    monkeypatch.setitem(stages.STAGE_TIMEOUT_S, "observability", 0.3)
    j = _wait(_submit(tmp_path, [], fetch_cause_counts=lambda *a: S.sleeper(2)())["job_id"],
              _done)
    assert j["status"] == "complete" and j["result_id"] is None
    assert j["stages"]["observability"]["status"] == "timeout"


def test_run_that_raises_is_a_failed_job(tmp_path):
    def no_layer(name, bbox):
        raise TimeoutError("overpass")
    j = _wait(_submit(tmp_path, [], load_layer=no_layer)["job_id"], _done)
    assert j["status"] == "failed" and j["result"] is None
    assert j["error"]["exception_class"] == "RuntimeError"      # run.py names the stage
    assert j["stages"]["road_layer"]["status"] == "failed"


def test_progress_never_changes_the_result():
    events = []
    with_p, _ = S.run(progress=events.append)
    without, _ = S.run()
    strip = lambda r: {k: v for k, v in r.items() if k not in ("created_utc", "runtime_s", "_maps")}
    assert strip(with_p)["outputs"] == strip(without)["outputs"]
    assert any(e.get("status") == "running" for e in events)


def test_job_ids_are_validated():
    assert not jobs.valid_id("../x") and not jobs.valid_id("j" + "0" * 23)
    assert jobs.valid_id("j" + "0" * 24)


def test_cancel_queued_job_removes_it_from_the_worker_queue(tmp_path):
    gate = threading.Event()
    pool = ThreadPoolExecutor(1)
    first = _submit(tmp_path, [], executor=pool, run_change=lambda *a: (gate.wait(30), S.fake_change(*a))[1])
    _wait(first["job_id"], lambda j: j["status"] == "running")
    second = jobs.submit((BBOX[0], BBOX[1], BBOX[2], BBOX[3] + 1e-4), START, END, name="queued",
                         root=str(tmp_path), executor=pool, producer=S.SynthProducer(),
                         commit=S.COMMIT, runner=_runner([]))
    assert jobs.get(second["job_id"])["queue_position"] == 1
    assert jobs.cancel(second["job_id"])["status"] == "cancelled"
    gate.set()
    assert _wait(first["job_id"], _done)["status"] == "complete"
    pool.shutdown()


def test_quota_error_fails_fast_and_cools_down_submission(tmp_path):
    try:
        job = _submit(tmp_path, [], init_ee=_quota_error)
        done = _wait(job["job_id"], _done)
        assert done["status"] == "failed"
        assert "satellite service is busy" in done["error"]["message"].lower()
        with pytest.raises(RuntimeError, match="satellite service is busy"):
            _submit(tmp_path, [])
    finally:
        jobs._quota_until = 0


def test_process_supervisor_terminates_a_hanging_live_worker(tmp_path, monkeypatch):
    """The default production path can terminate an EE call that ignores threads."""
    monkeypatch.setattr(jobs, "JOB_TIMEOUT_S", 1)
    monkeypatch.setattr(jobs, "HEARTBEAT_TIMEOUT_S", 1)
    monkeypatch.setenv("GEOWATCH_ENV", "production")
    monkeypatch.setattr(store, "analyze", _hang_forever)
    # cached is outside the child and must not touch real configuration here.
    monkeypatch.setattr(store, "cached", lambda *a, **kw: (None, None))
    job = jobs.submit(BBOX, START, END, name="hang", root=str(tmp_path))
    done = _wait(job["job_id"], _done, timeout=10)
    assert done["status"] == "failed"
    assert done["error"]["exception_class"] in ("JobTimeout", "HeartbeatTimeout")


def test_process_supervisor_cancels_a_running_live_worker(tmp_path, monkeypatch):
    monkeypatch.setenv("GEOWATCH_ENV", "production")
    monkeypatch.setattr(store, "analyze", _hang_forever)
    monkeypatch.setattr(store, "cached", lambda *a, **kw: (None, None))
    job = jobs.submit(BBOX, START, END, name="cancel", root=str(tmp_path))
    _wait(job["job_id"], lambda j: j["status"] == "running")
    assert jobs.cancel(job["job_id"])["status"] == "running"
    done = _wait(job["job_id"], _done, timeout=10)
    assert done["status"] == "cancelled"


def _big_result(*args, **kwargs):
    return {"result_id": "rbig", "cached": False, "stored": True, "result": {"stages": {}, "blob": "x" * 300_000}}


def test_process_supervisor_collects_a_result_larger_than_the_pipe_buffer(tmp_path, monkeypatch):
    """A child cannot exit until its result is read: it must not end as a heartbeat timeout."""
    monkeypatch.setattr(jobs, "HEARTBEAT_TIMEOUT_S", 2)
    monkeypatch.setenv("GEOWATCH_ENV", "production")
    monkeypatch.setattr(store, "analyze", _big_result)
    monkeypatch.setattr(store, "cached", lambda *a, **kw: (None, None))
    job = jobs.submit(BBOX, START, END, name="big", root=str(tmp_path))
    done = _wait(job["job_id"], _done, timeout=10)
    assert done["status"] == "complete", done["error"]
    assert len(done["result"]["blob"]) == 300_000


def test_repeated_clicks_during_a_slow_cache_lookup_make_one_job(tmp_path, monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(store, "cached", lambda *a, **kw: (time.sleep(0.2), (None, None))[1])
    pool = ThreadPoolExecutor(1)
    submit = lambda: jobs.submit(BBOX, START, END, name="clicks", root=str(tmp_path), executor=pool,
                                 analyze=lambda *a, **kw: gate.wait(30) and _big_result())
    with ThreadPoolExecutor(5) as clicks:
        ids = {f.result()["job_id"] for f in [clicks.submit(submit) for _ in range(5)]}
    gate.set()
    assert len(ids) == 1
    _wait(ids.pop(), _done)
    pool.shutdown()


def test_first_in_line_waits_for_the_running_job():
    jid = "j" + "1" * 24
    with jobs._guard:
        jobs._jobs[jid] = {"job_id": jid, "status": "queued"}
    try:
        assert jobs.get(jid)["estimated_wait_s"] == jobs.JOB_TIMEOUT_S
    finally:
        jobs._jobs.pop(jid)


# ── API ──

@pytest.fixture
def client(tmp_path, monkeypatch):
    import api
    monkeypatch.setattr(api, "RESULTS_ROOT", tmp_path)
    import analysis.run as R
    monkeypatch.setattr(R, "_default_deps", lambda: S.deps())
    from analysis.fractions import StandInFractions
    monkeypatch.setattr(StandInFractions, "fetch_composite", S.SynthProducer.fetch_composite)
    monkeypatch.setattr(StandInFractions, "unobserved_all", False, raising=False)
    from fastapi.testclient import TestClient
    return TestClient(api.app)


def _h():
    import api
    return {"X-API-Key": api.API_KEY}


REQ = {"west": BBOX[0], "south": BBOX[1], "east": BBOX[2], "north": BBOX[3],
       "start_date": START, "end_date": END, "aoi_label": "synth"}


def test_api_job_round_trip(client):
    assert client.post("/api/jobs", json=REQ).status_code == 401
    r = client.post("/api/jobs", json=REQ, headers=_h())
    assert r.status_code == 202, r.text
    jid = r.json()["job_id"]
    assert client.get(f"/api/jobs/{jid}").status_code == 401
    t0 = time.time()
    while time.time() - t0 < 60:
        j = client.get(f"/api/jobs/{jid}", headers=_h()).json()
        if j["status"] in ("complete", "failed"):
            break
        time.sleep(0.05)
    assert j["status"] == "complete" and j["stored"]
    again = client.post("/api/jobs", json=REQ, headers=_h()).json()
    assert again["status"] == "complete" and again["cached"] and again["result_id"] == j["result_id"]


def test_api_job_validation_matches_analyze(client):
    assert client.get("/api/jobs/nope", headers=_h()).status_code == 400
    assert client.get("/api/jobs/j" + "0" * 24, headers=_h()).status_code == 404
    big = {**REQ, "east": REQ["west"] + 1.0, "north": REQ["south"] + 1.0}
    for bad in (big, {**REQ, "aoi_label": "../x"}, {**REQ, "end_date": None},
                {**REQ, "demo": True}, {**REQ, "east": REQ["west"]}):
        assert client.post("/api/jobs", json=bad, headers=_h()).status_code == 400


def test_root_reports_the_aoi_limit(client):
    import api
    assert client.get("/", headers=_h()).json()["max_aoi_area_km2"] == api.MAX_AOI_AREA_KM2


# ── features: drawing data, absent is null ──

def test_features_are_null_where_not_measured_never_zero(client):
    rid = client.post("/api/analyze", json=REQ, headers=_h()).json()["result_id"]
    fc = client.get(f"/api/results/{rid}/features/grid").json()       # public
    assert fc["type"] == "FeatureCollection" and fc["features"]
    units = client.get(f"/api/results/{rid}/wards/grid?limit=1000").json()["units"]
    by_id = {u["unit_id"]: u for u in units}
    seen_null = False
    for ft in fc["features"]:
        p = ft["properties"]
        full = by_id[p["unit_id"]]["outputs"]["fractions"]
        assert ft["geometry"]["type"] in ("Polygon", "MultiPolygon")
        for f in fc["fractions"]:
            assert p[f] == full[f]["value"] and p[f"{f}_status"] == full[f]["status"]
            if p[f] is None:
                seen_null = True
                assert p[f"{f}_status"] in C.ABSENT
    assert seen_null       # impervious_total / paved / bare are not computed


# ── buildings: the run's outlines, from the cache only ──

def test_buildings_are_served_from_cache_and_never_fetched(client, tmp_path, monkeypatch):
    import json as _json
    from vector import sources
    monkeypatch.setattr(sources, "CACHE_DIR", str(tmp_path / "vcache"))

    def no_fetch(*a, **k):
        raise AssertionError("a public read must not fetch")
    monkeypatch.setattr(sources, "fetch_open_buildings", no_fetch)
    monkeypatch.setattr(sources, "fetch_osm_buildings", no_fetch)
    rid = client.post("/api/analyze", json=REQ, headers=_h()).json()["result_id"]
    assert client.get(f"/api/results/{rid}/buildings").status_code == 404     # not cached
    r = client.get(f"/api/results/{rid}").json()
    key = sources.bbox_key(r["request"]["aoi_label"], r["request"]["bbox"])
    ring = [[0, 0], [0, 1e-4], [1e-4, 1e-4], [1e-4, 0], [0, 0]]
    if r["footprint_source"] == "open_buildings_v3":
        d = tmp_path / "vcache" / "open_buildings"
        d.mkdir(parents=True)
        (d / f"{key}.geojson").write_text(_json.dumps({"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [ring]}}]}))
    else:
        d = tmp_path / "vcache" / "osm"
        d.mkdir(parents=True)
        (d / f"{key}__building.json").write_text(_json.dumps(
            [{"id": 1, "geometry": [{"lon": x, "lat": y} for x, y in ring]}]))
    fc = client.get(f"/api/results/{rid}/buildings").json()                  # public
    assert fc["features"][0]["geometry"]["coordinates"][0] == ring
