"""
FLOOD_V3_PLAN.md §6 step 3: each method that goes to a test runs on a 4 km2 area within the hosted job limits
(<= 400 MB, inside the timeout). Same harness as v2 (validation/v2/product_check.py): a fresh process in the hosted
runtime, one BLAS thread, failing if a package outside deploy/requirements-api.txt is imported; limits 400 MB and the
app's 240 s flood stage, inside the 900 s job.

M9 Compound and M7 Dam breach stopped at step 1 (fewer than 2 qualifying events), so they have no test and nothing to
ship; their check is recorded as not run with that reason.

CHOICE: M8 has no training events, so the area is the 2 km x 2 km square at the centre of the first (by id) event v1
used for M8 snowmelt: a seen cold-region river box, never a v3 test box.

    python -m validation.v3.product_check
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

from validation import protocol as P1
from validation.v2 import product_check as PC2
from validation.v3 import protocol as P

OUT = os.path.join(P.ROOT, "validation", "v3", "product_check.json")
CHILD = r"""
import json, math, resource, sys, time
t0 = time.time()
from validation import guard
guard.ee_init()
from validation.v3 import area
lon, lat = float(sys.argv[1]), float(sys.argv[2])
dy = 1000 / 111320; dx = dy / math.cos(math.radians(lat))
g, s, ok = area.ice_area_score([lon - dx, lat - dy, lon + dx, lat + dy])
bad = sorted(m for m in sys.modules if m.split('.')[0] in %r)
print(json.dumps({"seconds": round(time.time() - t0, 1), "peak_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 1),
                  "scored_cells": int(ok.sum()), "box_cells": int(ok.size), "non_hosted_modules": bad}))
""" % (PC2.HOSTED_ONLY,)


def area_of():
    man = json.load(open(os.path.join(P1.MANIFESTS, "snowmelt.json")))
    r = sorted((r for r in man["records"] if r["status"] == "used"), key=lambda r: r["id"])[0]
    return r["id"], r["centre"]


def run_ice():
    eid, (lon, lat) = area_of()
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"} | {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    res = {"area": f"2 km x 2 km at the centre of v1 M8 snowmelt event {eid}", "centre": [lon, lat],
           "limits": {"peak_mb": 400.0, "seconds": PC2.FLOOD_STAGE_S, "job_timeout_s": PC2.JOB_TIMEOUT_S},
           "runtime": "local, hosted pins (deploy/requirements-api.txt), 1 thread, fresh process"}
    try:
        p = subprocess.run([sys.executable, "-B", "-c", CHILD, str(lon), str(lat)], cwd=P.ROOT, env=env,
                           capture_output=True, text=True, timeout=PC2.JOB_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return res | {"ok": False, "reason": f"did not finish within the {PC2.JOB_TIMEOUT_S} s job timeout"}
    if p.returncode:
        return res | {"ok": False, "reason": "the run failed: " + (p.stderr.strip().splitlines() or ["?"])[-1][:200]}
    out = json.loads(p.stdout.strip().splitlines()[-1])
    why = []
    if out["peak_mb"] > 400.0:
        why.append(f"peak memory {out['peak_mb']} MB is above 400 MB")
    if out["seconds"] > PC2.FLOOD_STAGE_S:
        why.append(f"{out['seconds']} s is above the {PC2.FLOOD_STAGE_S} s flood stage limit")
    if out["non_hosted_modules"]:
        why.append("imports packages the hosted runtime lacks: " + ", ".join(out["non_hosted_modules"]))
    return res | out | {"ok": not why, "reason": "; ".join(why) or "within the limits"}


def run():
    stopped = {}
    for ty in ("compound", "embankment_dam_breach"):
        man = json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json")))
        stopped[ty] = {"ok": None, "run": False, "reason": f"not run: the type stopped at step 1 ({man['stop']})"}
    res = {"ice_jam": run_ice(), **stopped}
    json.dump(res, open(OUT, "w"), indent=1, sort_keys=True)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    from validation import guard
    guard.single_job()
    guard.wait("v3 product check")
    run()
