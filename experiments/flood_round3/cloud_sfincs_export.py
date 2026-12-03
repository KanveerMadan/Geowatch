"""R43 (compute only): export the remaining FloodNet SFINCS inputs, written by the frozen sfincs_drain.run_unit itself.
S.run is replaced by a copy of the input directory. run_unit's outputs go to an isolated directory and are deleted, so
no feature cache is touched. Nothing is simulated here; no label is read.

    python -m experiments.flood_round3.cloud_sfincs_export fetch    # IMERG and DEM caches (Earth Engine, 5 threads)
    python -m experiments.flood_round3.cloud_sfincs_export write    # inputs + manifest (local)
"""
import hashlib, json, os, shutil, socket, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from experiments.flood_round3 import heldout_r3 as H, rain311 as R3, sfincs_drain as SD, fine_feats as FF
ROOT = os.path.expanduser("~/.cache/geowatch/flood_round3/cloud")
REAL = SD.CACHE
FILES = ("sfincs.inp", "sfincs.dep", "sfincs.msk", "sfincs.prcp")
CHECK = 3                     # finished Mac pairs re-exported for the bit-for-bit check


def jobs():
    res = json.load(open(H.RESERVE))
    j = [(s, b) for s in res["floodnet_storms"] for b in H._active_boxes(s)]
    done = [x for x in j if os.path.exists(f"{REAL}/r3fn_{x[0]['peak_day']}_{x[1]}.npz")]
    left = [x for x in j if x not in done]
    chk = [done[i] for i in (0, len(done) // 2, len(done) - 1)][:CHECK]      # fixed by position, before any comparison
    return left, chk


def grid(box):
    return json.loads(str(np.load(f"{H.B.TABLES}/{box}.npz")["meta"]))["grid"]


def ref(s, box):              # the frozen harness's meta-only file (heldout_r3.fn_unit_feats), same content
    n = f"r3fn_{s['peak_day']}_{box}"
    rp = os.path.join(R3.REFS, f"{n}.npz")
    if not os.path.exists(rp):
        g = grid(box)
        meta = {"unit": n, "box": box, "event": s["peak_day"], "bbox": list(R3.lattice("nyc")[box]), "grid": g,
                "window": [s["window"][0] + "T00:00:00", s["window"][1] + "T00:00:00"]}
        np.savez_compressed(rp + ".tmp.npz", y3=np.full(int(np.prod(g["shape"])), -1, np.int8), meta=np.array(json.dumps(meta)))
        os.replace(rp + ".tmp.npz", rp)
    return n


def fetch():
    socket.setdefaulttimeout(120)
    from experiments.flood_round3.diagnose_ee import _init
    ee = _init()
    left, chk = jobs()
    L = R3.lattice("nyc")
    for b in sorted({b for _, b in left + chk}):
        FF.dem10(ee, b, list(L[b]), grid(b)["crs"])
    def one(x):
        s, b = x
        for k in range(4):
            try:
                SD.imerg_halfhourly(ee, list(L[b]), s["window"][0] + "T00:00:00", s["window"][1] + "T00:00:00"); return 1
            except Exception as e:      # noqa: BLE001
                err = f"{type(e).__name__} {str(e)[:80]}"
        print("IMERG failed", s["peak_day"], b, err, flush=True); return 0
    n = 0
    with ThreadPoolExecutor(5) as ex:
        for i, r in enumerate(ex.map(one, left + chk)):
            n += r
            if i % 50 == 0: print(i, "of", len(left) + len(chk), flush=True)
    print("FETCH DONE", n, "of", len(left) + len(chk), flush=True)


def write():
    iso = f"{ROOT}/iso"; inp = f"{ROOT}/inputs"; os.makedirs(iso, exist_ok=True); os.makedirs(inp, exist_ok=True)
    left, chk = jobs()
    import glob
    for f in glob.glob(f"{REAL}/imerg_*.json"):
        if not os.path.exists(f"{iso}/{os.path.basename(f)}"): os.symlink(f, f"{iso}/{os.path.basename(f)}")
    from experiments.flood_core.sfincs import sfincs_io as S
    man, blob = {}, {}
    def fake_run(d, **k):
        name = os.path.basename(d); out = f"{inp}/{name}"; shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
        hs = {}
        for f in FILES:
            h = hashlib.sha256(open(f"{d}/{f}", "rb").read()).hexdigest(); hs[f] = h
            if h in blob: os.link(blob[h], f"{out}/{f}")
            else: shutil.copy(f"{d}/{f}", f"{out}/{f}"); blob[h] = f"{out}/{f}"
        man[name] = hs; fake_run.shape = tuple(int(dict(l.replace(" ", "").split("=") for l in open(f"{d}/sfincs.inp"))[k].strip()) for k in ("nmax", "mmax"))
        return {"exit_code": "0"}
    S.run, S.read_map = fake_run, lambda d: {"hmax": np.zeros(fake_run.shape)}
    SD.CACHE = iso
    for s, b in left + chk:
        n = ref(s, b)
        p = f"{iso}/{n}.npz"
        if os.path.exists(p): os.remove(p)
        SD.run_unit(n, ee=object()); os.remove(p)      # inputs captured; the placeholder output is deleted
    json.dump({"image": "deltares/sfincs-cpu@sha256:cab764e13a6cbac11fff6a6116201bfab3eef33fd9f0892e47a4cacac14b3bf2",
               "check_pairs": [f"r3fn_{s['peak_day']}_{b}" for s, b in chk], "runs": man}, open(f"{ROOT}/manifest.json", "w"), indent=0)
    shutil.rmtree(iso)
    print("WRITE DONE", len(man), "runs", len(blob), "distinct files", flush=True)


if __name__ == "__main__":
    {"fetch": fetch, "write": write}[sys.argv[1]]()
