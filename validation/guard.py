"""One heavy job at a time, on mains power, with disk and memory to spare (the plan's rule 5)."""
from __future__ import annotations

import fcntl
import os
import shutil
import subprocess
import time

JOB_LOCK = "/private/tmp/geowatch-flood-final-job.lock"
EE_LOCK = "/private/tmp/geowatch-change-round2-ee.lock"
MIN_FREE_GB = 16
MIN_MEMORY_FREE_PCT = 10
_held = []


def single_job():
    fh = open(JOB_LOCK, "a")
    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)      # raises if another heavy job holds it
    _held.append(fh)


def _reason():
    try:
        if "AC Power" not in subprocess.check_output(["pmset", "-g", "batt"], text=True).splitlines()[0]:
            return "on battery"
        out = subprocess.check_output(["memory_pressure", "-Q"], text=True)
        pct = int(out.rsplit(":", 1)[1].strip().rstrip("%"))
        if pct < MIN_MEMORY_FREE_PCT:
            return f"memory free {pct}%"
    except (OSError, ValueError, subprocess.CalledProcessError):
        pass
    if shutil.disk_usage(os.path.expanduser("~")).free < MIN_FREE_GB * 1e9:
        return "less than 16 GB free"
    return None


def wait(label="", poll_s=30):
    """Pause until the machine is on mains power with disk and memory to spare."""
    said = None
    while (r := _reason()):
        if r != said:
            print(f"paused ({r}) before {label}", flush=True)
            said = r
        time.sleep(poll_s)


def ee_init():
    """Earth Engine, with every call under the shared lock (experiments/flood_round3/ee_lock.py)."""
    import ee
    import ee.data as D
    ee.Initialize(project=os.environ["GEE_PROJECT_ID"])
    ee.data.setDeadline(120_000)
    if not getattr(D, "_geowatch_locked", False):
        orig = D._execute_cloud_call

        def locked(*a, **k):
            with open(EE_LOCK, "a") as fh:
                fcntl.flock(fh, fcntl.LOCK_SH)
                try:
                    return orig(*a, **k)
                finally:
                    fcntl.flock(fh, fcntl.LOCK_UN)
        D._execute_cloud_call = locked
        D._geowatch_locked = True
    return ee
