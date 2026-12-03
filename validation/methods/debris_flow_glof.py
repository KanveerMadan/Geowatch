"""M6 glacial lake outburst: the pre-registered LAHARZ corridor (M6 v1). The section geometry, the coefficient 0.05
and the bisection are m6_physics.laharz_score unchanged, except that its trunk (25 % of the largest upstream area)
is replaced, as the plan says, by the steepest-descent path from the outlet. Corridor = score > 0."""
import numpy as np

C_WATER = 0.05
HUGGEL = (0.104, 1.42)          # V = 0.104 A^1.42 (m3, m2)


def area_volume(area_m2):
    return HUGGEL[0] * float(area_m2) ** HUGGEL[1]


def laharz_on_path(elev, path, volume_m3, c=C_WATER, cell=30.0):
    from scipy.ndimage import distance_transform_edt
    elev = np.asarray(elev, np.float64)
    if not path or not np.isfinite(volume_m3) or volume_m3 <= 0:
        return None
    trunk = np.zeros(elev.shape, bool)
    trunk[tuple(np.array(path).T)] = True
    trunk &= np.isfinite(elev)
    _, (ri, ci) = distance_transform_edt(~trunk, return_indices=True)
    h = elev - elev[ri, ci]
    sec = (ri * elev.shape[1] + ci).ravel()
    hv = h.ravel()
    ok = np.isfinite(hv)
    target = c * volume_m3 ** (2.0 / 3.0)
    hstar = np.full(hv.shape, np.nan)
    order = np.argsort(sec[ok], kind="stable")
    s_sorted, h_sorted = sec[ok][order], hv[ok][order]
    idx_sorted = np.flatnonzero(ok)[order]
    bounds = np.flatnonzero(np.diff(s_sorted)) + 1
    for a, b in zip(np.r_[0, bounds], np.r_[bounds, len(s_sorted)]):
        hs = h_sorted[a:b]
        lo, hi = float(np.min(hs)), float(np.min(hs)) + 1.0
        while np.sum(np.clip(hi - hs, 0, None)) * cell < target and hi - lo < 1e4:
            hi = lo + 2 * (hi - lo)
        for _ in range(40):
            mid = (lo + hi) / 2
            if np.sum(np.clip(mid - hs, 0, None)) * cell < target:
                lo = mid
            else:
                hi = mid
        hstar[idx_sorted[a:b]] = hi
    return (hstar - hv).reshape(elev.shape)
