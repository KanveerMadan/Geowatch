"""R43 (compute only): use VM SFINCS outputs through the frozen pipeline. Only sfincs_io.run/read_map are substituted;
inputs are rewritten by the frozen run_unit and must hash-match both the manifest and what the VM recorded.

    python -m experiments.flood_round3.cloud_sfincs_use check          # 3 finished Mac pairs, every VM setting, bit-for-bit
    python -m experiments.flood_round3.cloud_sfincs_use build <k> 3    # frozen heldout_r3 build fn <k> 3 on accepted outputs
"""
import hashlib, json, os, shutil, sys
import numpy as np
from experiments.flood_core.sfincs import sfincs_io as S
from experiments.flood_round3 import sfincs_drain as SD
ROOT = os.path.expanduser("~/.cache/geowatch/flood_round3/cloud")
REAL = SD.CACHE
MAN = json.load(open(f"{ROOT}/manifest.json"))
_cur = {}


def patch(outdir, fallback=None):
    real_run, real_read = S.run, S.read_map

    def run(d, **k):
        n = os.path.basename(d); p = f"{outdir}/{n}.npz"; _cur.pop(d, None)
        if not os.path.exists(p):
            if fallback: return real_run(d, **k)                 # not on the VM: the ordinary local run
            raise RuntimeError(f"no VM output for {n}")
        z = np.load(p, allow_pickle=False); meta = json.loads(str(z["meta"]))
        here = {f: hashlib.sha256(open(f"{d}/{f}", "rb").read()).hexdigest() for f in MAN["runs"][n]}
        if not (here == MAN["runs"][n] == meta["inputs"]):
            raise RuntimeError(f"input hash mismatch for {n}")
        _cur[d] = {k: z[k] for k in z.files if k != "meta"}
        return {"exit_code": meta["rc"], "log_tail": meta["log_tail"]}
    S.run = run
    S.read_map = lambda d: _cur.pop(d) if d in _cur else real_read(d)


def check():
    import glob
    res, iso = {}, f"{ROOT}/check_iso"
    for cfg in sorted(os.listdir(f"{ROOT}/calib")):
        shutil.rmtree(iso, ignore_errors=True); os.makedirs(iso)
        for f in glob.glob(f"{REAL}/imerg_*.json"): os.symlink(f, f"{iso}/{os.path.basename(f)}")
        SD.CACHE = iso; patch(f"{ROOT}/calib/{cfg}")
        out = {}
        for n in MAN["check_pairs"]:
            try:
                a, b = SD.run_unit(n, ee=object()), np.load(f"{REAL}/{n}.npz")
                for k in SD.FEATS:
                    d = np.abs(a[k] - b[k]); out[f"{n}:{k}"] = {"identical": a[k].tobytes() == b[k].tobytes(),
                        "cells_differing": int((a[k] != b[k]).sum() - (np.isnan(a[k]) & np.isnan(b[k])).sum()), "max_abs_diff_m": float(np.nanmax(d))}
            except Exception as e:          # noqa: BLE001
                out[n] = {"identical": False, "error": f"{type(e).__name__}: {str(e)[:120]}"}
        res[cfg] = {"accepted": len(out) == len(MAN["check_pairs"]) * len(SD.FEATS) and all(v["identical"] for v in out.values()), "detail": out}
        print(cfg, "ACCEPTED" if res[cfg]["accepted"] else "rejected", out, flush=True)
    shutil.rmtree(iso, ignore_errors=True); json.dump(res, open(f"{ROOT}/check_result.json", "w"), indent=1)


def build(k, n):
    r = json.load(open(f"{ROOT}/check_result.json")); cfg = open(f"{ROOT}/out/CONFIG").read().strip()
    if not r.get(cfg, {}).get("accepted"): raise SystemExit(f"VM setting {cfg!r} did not pass the bit-for-bit check")
    patch(f"{ROOT}/out", fallback=True)
    from experiments.flood_round3 import heldout_r3 as H
    return H.build("fn", k, n)


if __name__ == "__main__":
    check() if sys.argv[1] == "check" else build(int(sys.argv[2]), int(sys.argv[3]))
