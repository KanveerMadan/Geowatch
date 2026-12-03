"""One heavy job at a time, with battery, disk and memory to spare (the plan's rule 5 and its decisions log, §8)."""
from __future__ import annotations

import fcntl
import os
import re
import shutil
import subprocess
import time

JOB_LOCK = "/private/tmp/geowatch-flood-final-job.lock"
EE_LOCK = "/private/tmp/geowatch-change-round2-ee.lock"
MIN_FREE_GB = 16
MIN_MEMORY_FREE_PCT = 10
BATTERY_PAUSE_BELOW_PCT = 20       # on battery: pause below 20%,
BATTERY_RESUME_ABOVE_PCT = 30      # and resume above 30% or when plugged in
_held = []


def single_job():
    fh = open(JOB_LOCK, "a")
    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)      # raises if another heavy job holds it
    _held.append(fh)


def battery_low(pmset, paused):
    """pmset: the text of `pmset -g batt`; paused: already paused for the battery. Mains power, or no battery, is never low."""
    lines = pmset.splitlines()
    if not lines or "AC Power" in lines[0]:
        return False
    m = re.search(r"(\d+)%", pmset)
    if m is None:
        return paused
    pct = int(m.group(1))
    return pct <= BATTERY_RESUME_ABOVE_PCT if paused else pct < BATTERY_PAUSE_BELOW_PCT


def _out(*cmd):
    try:
        return subprocess.check_output(cmd, text=True)
    except (OSError, subprocess.CalledProcessError):
        return ""


def _reason(paused=False):
    if battery_low(_out("pmset", "-g", "batt"), paused):
        return "battery low"
    m = re.search(r"(\d+)%\s*$", _out("memory_pressure", "-Q"))
    if m and int(m.group(1)) < MIN_MEMORY_FREE_PCT:
        return f"memory free {m.group(1)}%"
    if shutil.disk_usage(os.path.expanduser("~")).free < MIN_FREE_GB * 1e9:
        return "less than 16 GB free"
    return None


def wait(label="", poll_s=30):
    """Pause while the battery is low, memory is short or the disk is nearly full; then go on."""
    said = None
    low = False
    while (r := _reason(low)):
        low = r == "battery low"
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
