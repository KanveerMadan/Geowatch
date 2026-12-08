"""Bounded, cancellable analysis jobs for the public explorer."""
from __future__ import annotations

import copy
import multiprocessing
import os
import re
import secrets
import threading
import time
from queue import Empty
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from analysis import store

MAX_CONCURRENT_RUNS = int(os.getenv("GEOWATCH_JOB_WORKERS", "1"))
MAX_QUEUE = int(os.getenv("GEOWATCH_JOB_QUEUE", "5"))
JOB_TIMEOUT_S = int(os.getenv("GEOWATCH_JOB_TIMEOUT_S", "900"))
HEARTBEAT_TIMEOUT_S = int(os.getenv("GEOWATCH_JOB_HEARTBEAT_S", "300"))
if MAX_CONCURRENT_RUNS not in (1, 2) or MAX_QUEUE < 0:
    raise ValueError("invalid job worker or queue limit")

MAX_JOBS_KEPT = 200
JOB_ID_PATTERN = re.compile(r"j[0-9a-f]{24}")
QUOTA_MESSAGE = "The satellite service is busy right now. Please try again in a little while."

_jobs: "OrderedDict[str, dict]" = OrderedDict()
_futures, _cancel, _processes = {}, {}, {}
_guard = threading.RLock()
_pool = ThreadPoolExecutor(MAX_CONCURRENT_RUNS, thread_name_prefix="analysis-job")
_quota_until = 0.0


def valid_id(jid: str) -> bool:
    return isinstance(jid, str) and JOB_ID_PATTERN.fullmatch(jid) is not None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _touch(job) -> None:
    job["updated_utc"] = _now()
    job["updated_monotonic"] = time.monotonic()


def _queue_position(jid: str) -> int | None:
    queued = [key for key, job in _jobs.items() if job["status"] == "queued"]
    return queued.index(jid) + 1 if jid in queued else None


def get(jid: str) -> dict | None:
    with _guard:
        job = _jobs.get(jid)
        if job is None:
            return None
        out = copy.deepcopy(job)
        out.pop("updated_monotonic", None)
        if out["status"] == "queued":
            out["queue_position"] = _queue_position(jid)
            out["queue_limit"] = MAX_QUEUE
            # Upper bound: the running job(s) ahead plus every queued one ahead.
            out["estimated_wait_s"] = ((out["queue_position"] - 1) // MAX_CONCURRENT_RUNS + 1) * JOB_TIMEOUT_S
        return out


def _update(jid: str, fn) -> None:
    with _guard:
        job = _jobs.get(jid)
        if job is not None:
            fn(job)
            _touch(job)


def _twin(request: dict, name: str) -> str | None:
    return next((job["job_id"] for job in _jobs.values() if job["status"] in ("queued", "running")
                 and {**job["request"], "aoi_label": name} == request), None)


def _remember(job: dict) -> None:
    with _guard:
        _jobs[job["job_id"]] = job
        while len(_jobs) > MAX_JOBS_KEPT:
            old = next((key for key, value in _jobs.items()
                        if value["status"] in ("complete", "failed", "cancelled", "interrupted")), None)
            if old is None:
                break
            del _jobs[old]


def _error(kind: str, message: str) -> dict:
    return {"exception_class": kind, "message": message}


def _fail(jid: str, kind: str, message: str, status="failed") -> None:
    def apply(job):
        if job["status"] in ("complete", "failed", "cancelled", "interrupted"):
            return
        job.update(status=status, finished_utc=_now(), error=_error(kind, message))
    _update(jid, apply)


def _on_event(jid: str, event: dict) -> None:
    def apply(job):
        if job["status"] != "running":
            return
        if "outputs" in event:
            job["partial"].update(event["outputs"])
        elif "stage" in event:
            job["stages"][event["stage"]] = {key: value for key, value in event.items() if key != "stage"}
    _update(jid, apply)


def _finish(jid: str, out: dict) -> None:
    def apply(job):
        if job["status"] != "running":
            return
        result = out["result"]
        job.update(status="complete", finished_utc=_now(), result_id=out["result_id"],
                   cached=out["cached"], stored=out["stored"], result=result,
                   stages=result.get("stages", job["stages"]), partial={},
                   not_stored_because=out.get("not_stored_because"))
    _update(jid, apply)


def _quota(error: BaseException) -> bool:
    return bool(re.search(r"quota|rate.?limit|too many concurrent|resource exhausted|\b429\b", str(error), re.I))


def _child_analyze(result_q, event_q, args, kw):
    try:
        out = store.analyze(*args, run_kwargs={"progress": event_q.put}, **kw)
        result_q.put(("result", out))
    except BaseException as exc:
        result_q.put(("error", type(exc).__name__, str(exc)[:500], _quota(exc)))


def _run_process(jid: str, args: tuple, kw: dict, cancelled: threading.Event) -> None:
    """A separate process can be ended when an EE call blocks below Python."""
    global _quota_until
    ctx = multiprocessing.get_context("fork")
    results, events = ctx.Queue(), ctx.Queue()
    process = ctx.Process(target=_child_analyze, args=(results, events, args, kw), daemon=True)
    process.start()
    with _guard:
        _processes[jid] = process
    started = last = time.monotonic()
    message = None
    try:
        while process.is_alive():
            # A child cannot exit until its queued result is read (pipe buffer ~64 KB).
            if message is None:
                try:
                    message = results.get_nowait()
                except Empty:
                    pass
            while True:
                try:
                    event = events.get_nowait()
                except Empty:
                    break
                _on_event(jid, event)
                last = time.monotonic()
            now = time.monotonic()
            if cancelled.is_set():
                process.terminate()
                _fail(jid, "Cancelled", "Analysis cancelled by the user.", "cancelled")
                return
            if now - started > JOB_TIMEOUT_S:
                process.terminate()
                _fail(jid, "JobTimeout", "Analysis exceeded the 15 minute service limit.")
                return
            if now - last > HEARTBEAT_TIMEOUT_S:
                process.terminate()
                _fail(jid, "HeartbeatTimeout", "Analysis stopped making progress and was stopped.")
                return
            process.join(.2)
        while True:
            try:
                event = events.get_nowait()
            except Empty:
                break
            _on_event(jid, event)
        if cancelled.is_set():
            _fail(jid, "Cancelled", "Analysis cancelled by the user.", "cancelled")
            return
        if message is None:
            try:
                message = results.get(timeout=1)
            except Empty:
                _fail(jid, "WorkerExit", "Analysis worker exited without a result.")
                return
        if message[0] == "result":
            _finish(jid, message[1])
        elif message[3]:
            _quota_until = time.monotonic() + 300
            _fail(jid, message[1], QUOTA_MESSAGE)
        else:
            _fail(jid, message[1], message[2])
    finally:
        if process.is_alive():
            process.kill()
        process.join(2)
        with _guard:
            _processes.pop(jid, None)
        results.close(); events.close()


def _run_thread(jid: str, args: tuple, kw: dict, analyze, cancelled: threading.Event) -> None:
    """Injected test runners may be closures, so they stay in-process."""
    global _quota_until
    try:
        out = analyze(*args, run_kwargs={"progress": lambda event: _on_event(jid, event)}, **kw)
    except Exception as exc:
        if _quota(exc):
            _quota_until = time.monotonic() + 300
            _fail(jid, type(exc).__name__, QUOTA_MESSAGE)
        else:
            _fail(jid, type(exc).__name__, str(exc)[:500])
        return
    if cancelled.is_set():
        _fail(jid, "Cancelled", "Analysis cancelled by the user.", "cancelled")
    else:
        _finish(jid, out)


def _run(jid: str, args: tuple, kw: dict, analyze, use_process: bool, cancelled: threading.Event) -> None:
    _update(jid, lambda job: job.update(status="running", started_utc=_now()))
    if use_process:
        _run_process(jid, args, kw, cancelled)
    else:
        _run_thread(jid, args, kw, analyze, cancelled)


def cancel(jid: str) -> dict | None:
    with _guard:
        job = _jobs.get(jid)
        if job is None:
            return None
        if job["status"] == "queued":
            future = _futures.get(jid)
            if future and future.cancel():
                job.update(status="cancelled", finished_utc=_now(), error=_error("Cancelled", "Analysis cancelled by the user."))
                _touch(job)
        elif job["status"] == "running":
            _cancel[jid].set()
            process = _processes.get(jid)
            if process and process.is_alive():
                process.terminate()
        return copy.deepcopy(job)


def submit(bbox, start, end, *, name: str, boundary_id: str | None = None,
           root: str = store.RESULTS_ROOT, executor=None, analyze=None, **analyze_kw) -> dict:
    """Start a bounded job or serve an immutable cached result immediately."""
    global _quota_until
    analyze = analyze or store.analyze
    request = {"bbox": list(bbox), "start_date": start, "end_date": end,
               "aoi_label": name, "boundary_layer_id": boundary_id}
    with _guard:
        if time.monotonic() < _quota_until:
            raise RuntimeError(QUOTA_MESSAGE)
        twin = _twin(request, name)
        if twin:
            return copy.deepcopy(_jobs[twin])
        if sum(job["status"] == "queued" for job in _jobs.values()) >= MAX_QUEUE:
            raise RuntimeError("The server queue is full. Please try again in a few minutes.")
    rid, hit = store.cached(bbox, start, end, boundary_id=boundary_id, root=root,
                            producer=analyze_kw.get("producer"), commit=analyze_kw.get("commit"))
    jid = "j" + secrets.token_hex(12)
    job = {"job_id": jid, "status": "queued", "created_utc": _now(), "updated_utc": _now(),
           "updated_monotonic": time.monotonic(), "request": request, "stages": {}, "partial": {},
           "result_id": None, "result": None, "cached": False, "stored": False, "error": None}
    if hit is not None:
        job.update(status="complete", finished_utc=job["created_utc"], result_id=rid, cached=True,
                   stored=True, result=hit, stages=hit.get("stages", {}))
        _remember(job)
        return get(jid)
    with _guard:
        # Check again with the insert: repeated clicks arrive together during the slow cache lookup.
        twin = _twin(request, name)
        if twin:
            return copy.deepcopy(_jobs[twin])
        _remember(job)
    kw = {"name": name, "boundary_id": boundary_id, "root": root, **analyze_kw}
    cancelled = threading.Event()
    use_process = (os.getenv("GEOWATCH_ENV") == "production" and executor is None
                   and analyze is store.analyze and not analyze_kw.get("runner"))
    future = (executor or _pool).submit(_run, jid, (bbox, start, end), kw, analyze, use_process, cancelled)
    with _guard:
        _futures[jid], _cancel[jid] = future, cancelled
    return get(jid)
