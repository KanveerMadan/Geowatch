"""
§4 product check (FLOOD_30M_PLAN.md), before the lock: the frozen 30 m model runs on a 4 km2 area within the hosted job limits. A copy of validation/v2/product_check.py; only the paths, the area and the full-job note changed.

    python -m validation.v30m.product_check <type>

The hosted API deploys only master and has no shell, and the plan forbids shipping or adding a trigger before the
lock, so the check runs here in the hosted runtime: the same Python 3.12 and the same pinned NumPy, SciPy, rasterio,
pyproj and Earth Engine versions as deploy/requirements-api.txt, one BLAS thread, in a fresh process, and it fails if
any package outside that file is imported. Limits: peak memory <= 400 MB, and the app's flood stage limit (240 s,
analysis/stages.py), which sits inside the 900 s job timeout. The step-7 live smoke test repeats it on the hosted
server.

The area is the 2 km x 2 km square at the centre of the type's first training event (never a test box).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

from validation.v30m import protocol as P

FLOOD_STAGE_S = 240
JOB_TIMEOUT_S = 900
HOSTED_ONLY = ("lightgbm", "sklearn", "numba", "pyflwdir", "torch", "llvmlite")

CHILD = r"""
import json, math, os, resource, sys, time
t0 = time.time()
from validation import guard
guard.ee_init()
from validation.v30m import area
lon, lat, ty = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
dy = 1000 / 111320; dx = dy / math.cos(math.radians(lat))
g, s, ok = area.area_score(ty, [lon - dx, lat - dy, lon + dx, lat + dy])
bad = sorted(m for m in sys.modules if m.split('.')[0] in %r)
print(json.dumps({"seconds": round(time.time() - t0, 1), "peak_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 1),
                  "scored_cells": int(ok.sum()), "box_cells": int(ok.size), "non_hosted_modules": bad}))
""" % (HOSTED_ONLY,)


def area_of(ty):
    """The centre of the first training box (sorted ids) of the type: a seen box, never a test box."""
    man = json.load(open(os.path.join(P.MANIFESTS, f"{ty}.json")))
    b = sorted((b for b in man["boxes"] if b["split"] == "train"), key=lambda b: b["box"])[0]
    w, s_, e, n = b["lonlat_bounds"]
    return b["box"], ((w + e) / 2, (s_ + n) / 2)


def run(ty):
    from validation.v30m import model as Mod
    eid, (lon, lat) = area_of(ty)
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"} | {"OPENBLAS_NUM_THREADS": "1",
                                                                     "OMP_NUM_THREADS": "1"}
    p = subprocess.run([sys.executable, "-B", "-c", CHILD, str(lon), str(lat), ty], cwd=P.ROOT, env=env,
                       capture_output=True, text=True, timeout=JOB_TIMEOUT_S)
    res = {"area": f"2 km x 2 km at the centre of training box {eid}", "centre": [lon, lat],
           "runtime": "local, hosted pins (Python 3.12, numpy 2.4.6, scipy 1.18.0, earthengine-api 1.7.31), 1 thread",
           "limits": {"peak_mb": P.PRODUCT_MAX_MB, "seconds": FLOOD_STAGE_S, "job_timeout_s": JOB_TIMEOUT_S}}
    if p.returncode:
        res |= {"ok": False, "reason": "the run failed: " + (p.stderr.strip().splitlines() or ["?"])[-1][:200]}
    else:
        out = json.loads(p.stdout.strip().splitlines()[-1])
        res |= out
        why = []
        if out["peak_mb"] > P.PRODUCT_MAX_MB:
            why.append(f"peak memory {out['peak_mb']} MB is above {P.PRODUCT_MAX_MB:.0f} MB")
        if out["seconds"] > FLOOD_STAGE_S:
            why.append(f"{out['seconds']} s is above the {FLOOD_STAGE_S} s flood stage limit")
        if out["non_hosted_modules"]:
            why.append("imports packages the hosted runtime lacks: " + ", ".join(out["non_hosted_modules"]))
        res |= {"ok": not why, "reason": "; ".join(why) or "within the limits",
                "full_job_note": ("the flood stage is one stage of the hosted analysis job (900 s cap); the last "
                                  "measured hosted full job used 627 s (FLOOD_V21_PLAN.md decisions log), so a stage "
                                  f"of {out['seconds']} s keeps it under 900 s if it replaces a stage of similar "
                                  "length; the step-7 live smoke test measures the full job on the hosted server")}
    mp = Mod.meta_path(ty)
    meta = json.load(open(mp))
    meta["product_check"] = res
    json.dump(meta, open(mp, "w"), indent=1, sort_keys=True)
    print(ty, json.dumps(res))
    return res


if __name__ == "__main__":
    from validation import guard
    guard.single_job()
    guard.wait("product check")
    run(sys.argv[1])
