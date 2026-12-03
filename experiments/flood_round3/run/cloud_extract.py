import sys, hashlib, json, os, h5py, numpy as np
d, n, rc, o = sys.argv[1:5]
with h5py.File(d + "/sfincs_map.nc", "r") as f:
    z = {k: f[k][()] for k in ("hmax", "zsmax") if k in f}            # exactly what run_unit reads from the map
h = {f: hashlib.sha256(open(f"{d}/{f}", "rb").read()).hexdigest() for f in ("sfincs.inp", "sfincs.dep", "sfincs.msk", "sfincs.prcp")}
log = open(d + "/log.txt", errors="replace").read()
assert z and rc == "0"
np.savez_compressed(f"{o}/.{n}.tmp.npz", **z, meta=json.dumps({"rc": rc, "inputs": h, "log_tail": log[-300:]}))
os.replace(f"{o}/.{n}.tmp.npz", f"{o}/{n}.npz")
