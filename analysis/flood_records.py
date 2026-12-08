"""
The only source of flood results (FLOOD_FINAL_PLAN.md).

A flood type shows a score only when `results/<type>.json` holds a signed
record whose outcome is `validated` or `validated_baseline`. Everything else
-- no record yet, a record that failed its bar, a record that does not match
its own hash -- is `unavailable` with a reason and no value, tier or map.
Missing evidence is never a score. FLOOD_RESULTS.md is generated from the same records (python -m
analysis.flood_results).
"""
from __future__ import annotations

import hashlib
import json
import os

from analysis import contract as C

RESULTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")
VALIDATED, BASELINE, UNAVAILABLE = C.FLOOD_STATUSES
IN_PROGRESS = "validation in progress"
# Types the plan does not test: always unavailable, whatever the records say.
NOT_OFFERED = {"groundwater": "not measurable: no water-table observation to test against",
               "tsunami": "out of scope"}
# The plan scores M8's snowmelt part and records its ice-jam part separately.
RECORD_NAME = {"snowmelt_ice_jam": "snowmelt"}
ALSO = {"snowmelt_ice_jam": ("ice_jam", "Ice jam")}
RECORD_URL = "https://github.com/KanveerMadan/Geowatch/blob/flood-final-results/results/{}.json"
# FLOOD_V2_PLAN.md: a type whose v2 record (results_v2/<type>.json) is `validated` ships the v2 method and shows that
# record; otherwise its v1 record stands. The v1 records are never changed.
V2_TYPES = ("fluvial", "flash_flood", "snowmelt", "pluvial")
V2_PROTOCOL = "FLOOD_V2_PLAN.md"
V2_RECORD_URL = "https://github.com/KanveerMadan/Geowatch/blob/flood-v2-results/results_v2/{}.json"
# FLOOD_V3_PLAN.md: the three types v1 recorded as unavailable get their final record for this release from
# results_v3/<type>.json, whatever its outcome. The v1 and v2 records are never changed.
V3_TYPES = ("ice_jam", "compound", "embankment_dam_breach")
V3_PROTOCOL = "FLOOD_V3_PLAN.md"
V3_RECORD_URL = "https://github.com/KanveerMadan/Geowatch/blob/flood-v3-results/results_v3/{}.json"
V3_METHOD = {"ice_jam": "It ships plain elevation, the same ranking as this map."}
# FLOOD_V21_PLAN.md: M8 snowmelt's v2.1 record (results_v21/snowmelt.json), when `validated`, takes the place of its v1
# and v2 records; otherwise they stand. The v1, v2 and v3 records are never changed.
V21_TYPES = ("snowmelt",)
V21_PROTOCOL = "FLOOD_V21_PLAN.md"
V21_RECORD_URL = "https://github.com/KanveerMadan/Geowatch/blob/flood-v21-results/results_v21/{}.json"
# FLOOD_30M_PLAN.md §6: for the app, the 30 m record (results_30m/<type>.json) is the authority.
# - passed at 30 m (`validated` / `validated_baseline`): the 30 m record, method and map;
# - failed at 30 m but passed earlier at 250 m: the earlier record, shown at 250 m only and labelled NEIGHBOURHOOD,
#   with links to both records;
# - otherwise (failed at both scales, or an earlier pass that was not at 250 m): the 30 m record, `unavailable`.
# Glacial lake (debris_flow_glof) has no 30 m record and keeps its v1 scenario result. Earlier records never change.
V30M_TYPES = ("fluvial", "waterlogging", "coastal", "flash_flood", "pluvial", "snowmelt", "ice_jam", "compound",
              "embankment_dam_breach")
V30M_PROTOCOL = "FLOOD_30M_PLAN.md"
V30M_RECORD_URL = "https://github.com/KanveerMadan/Geowatch/blob/flood-30m-results/results_30m/{}.json"
# Types whose earlier pass was on 250 m cells (v1 GFD boxes, v2, v2.1, v3). M2 and M3 were tested on 30 m cells in
# 8 km boxes, so they have no 250 m pass to fall back on.
PROVEN_250M = ("fluvial", "flash_flood", "coastal", "snowmelt", "ice_jam")
NEIGHBOURHOOD = "neighbourhood-scale ranking (proven at 250 m, not at 30 m)"


def record_name(module: str) -> str:
    return RECORD_NAME.get(module, module)


def record_sha256(record: dict) -> str:
    """The hash a record is signed with: its own content without the signature."""
    body = {k: v for k, v in record.items() if k != "result_sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()    # = validation.evaluate.content_sha


def _read(path: str, flood_type: str) -> dict | None:
    try:
        with open(path) as fh:
            rec = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(rec, dict) or rec.get("type") != flood_type \
            or rec.get("outcome") not in C.FLOOD_STATUSES \
            or rec.get("result_sha256") != record_sha256(rec):
        return None
    return rec


def v2_dir(root: str | None = None) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(root or RESULTS_DIR)), "results_v2")


def v21_dir(root: str | None = None) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(root or RESULTS_DIR)), "results_v21")


def v30m_dir(root: str | None = None) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(root or RESULTS_DIR)), "results_30m")


def load_30m(flood_type: str, root: str | None = None) -> dict | None:
    """The type's 30 m record (FLOOD_30M_PLAN.md), or None."""
    r = _read(os.path.join(v30m_dir(root), f"{flood_type}.json"), flood_type)
    return r if r is not None and r.get("protocol") == V30M_PROTOCOL else None


def v3_dir(root: str | None = None) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(root or RESULTS_DIR)), "results_v3")


def load(flood_type: str, root: str | None = None, v2: bool = True) -> dict | None:
    """The type's record, or None. A record that is unreadable, is for another
    type, has an unknown outcome or fails its own hash counts as no record.
    With v2 (the app): a `validated` v2.1 or v2 record of the type takes the v1 record's place (v2.1 first), a v3
    record of a v3 type takes it whatever its outcome, and then the 30 m record decides (FLOOD_30M_PLAN.md §6)."""
    earlier = _earlier(flood_type, root, v2)
    if not v2 or flood_type not in V30M_TYPES:
        return earlier
    r30 = load_30m(flood_type, root)
    if r30 is None or r30["outcome"] in (VALIDATED, BASELINE):
        return r30 or earlier
    if flood_type in PROVEN_250M and earlier is not None and earlier["outcome"] in (VALIDATED, BASELINE):
        return earlier
    return r30


def _earlier(flood_type: str, root: str | None, v2: bool) -> dict | None:
    rec = _read(os.path.join(root or RESULTS_DIR, f"{flood_type}.json"), flood_type)
    if v2 and flood_type in V3_TYPES:
        r3 = _read(os.path.join(v3_dir(root), f"{flood_type}.json"), flood_type)
        if r3 is not None and r3.get("protocol") == V3_PROTOCOL:
            return r3
    if v2 and flood_type in V21_TYPES:
        r21 = _read(os.path.join(v21_dir(root), f"{flood_type}.json"), flood_type)
        if r21 is not None and r21.get("protocol") == V21_PROTOCOL and r21["outcome"] == VALIDATED:
            return r21
    if v2 and flood_type in V2_TYPES:
        r2 = _read(os.path.join(v2_dir(root), f"{flood_type}.json"), flood_type)
        if r2 is not None and r2.get("protocol") == V2_PROTOCOL and r2["outcome"] == VALIDATED:
            return r2
    return rec


def neighbourhood(rec: dict | None, root: str | None = None) -> dict | None:
    """For a record shown at 250 m only (§6), its 30 m record in brief; else None."""
    if not rec or is_v30m(rec) or rec.get("type") not in PROVEN_250M:
        return None
    r30 = load_30m(rec["type"], root)
    if r30 is None or r30["outcome"] in (VALIDATED, BASELINE):
        return None
    return {"label": NEIGHBOURHOOD, "outcome": r30["outcome"], "reason": r30.get("reason"),
            "result_sha256": r30["result_sha256"], "url": V30M_RECORD_URL.format(r30["type"])}


def is_v2(rec: dict | None) -> bool:
    return bool(rec) and rec.get("protocol") == V2_PROTOCOL


def is_v21(rec: dict | None) -> bool:
    return bool(rec) and rec.get("protocol") == V21_PROTOCOL


def is_v30m(rec: dict | None) -> bool:
    return bool(rec) and rec.get("protocol") == V30M_PROTOCOL


def is_v3(rec: dict | None) -> bool:
    return bool(rec) and rec.get("protocol") == V3_PROTOCOL


def version(root: str | None = None) -> str:
    """Hash of every record present, so a new record is a new result version."""
    names = {record_name(t["module"]) for t in C.FLOOD_TAXONOMY.values()} | {n for n, _ in ALSO.values()}
    v = {n: (load(n, root) or {}).get("result_sha256") for n in sorted(names)}
    v30 = {n: (load_30m(n, root) or {}).get("result_sha256") for n in V30M_TYPES}
    return C.sha256_json(v if not any(v30.values()) else {"records": v, "records_30m": v30})


def summary(rec: dict, root: str | None = None) -> dict:
    """What an output carries of its record."""
    m = rec.get("means")
    if (is_v2(rec) or is_v21(rec) or is_v3(rec) or is_v30m(rec)) and m:     # the app reads candidate / baseline
        m = {"candidate": m["method"], "baseline": m["elevation"]}
    url = (V30M_RECORD_URL if is_v30m(rec) else V3_RECORD_URL if is_v3(rec) else V21_RECORD_URL if is_v21(rec)
           else V2_RECORD_URL if is_v2(rec) else RECORD_URL)
    out = {"type": rec["type"], "outcome": rec["outcome"], "reason": rec.get("reason"),
           "n_events": rec.get("n_events"), "means": m, "result_sha256": rec["result_sha256"],
           "url": url.format(rec["type"])}
    nb = neighbourhood(rec, root)
    if nb:
        out["scale_label"] = nb["label"]
        out["record_30m"] = {k: nb[k] for k in ("outcome", "reason", "result_sha256", "url")}
    return out


def also(module: str, root: str | None = None) -> str | None:
    """The recorded outcome of a type's other part, in one line."""
    if module not in ALSO:
        return None
    n, label = ALSO[module]
    rec = load(n, root)
    nb = neighbourhood(rec, root)
    tail = (f" Shown as a {nb['label']}; 30 m record ({nb['outcome']}: {nb['reason']}): {nb['url']}" if nb else "")
    if rec and is_v30m(rec):
        return f"{label}: {rec['outcome']} at 30 m ({rec.get('reason')}). Record: {V30M_RECORD_URL.format(n)}"
    if rec and is_v3(rec):
        extra = V3_METHOD.get(n) if rec["outcome"] in (VALIDATED, BASELINE) else None
        return (f"{label}: {rec['outcome']} ({rec.get('reason')})." + (f" {extra}" if extra else "")
                + f" Record: {V3_RECORD_URL.format(n)}" + tail)
    return f"{label}: {rec['outcome']} ({rec.get('reason')})" if rec else f"{label}: unavailable ({IN_PROGRESS})"


def status_of(flood_type: str, root: str | None = None) -> tuple:
    """(status, reason) for one type, from its record alone."""
    if flood_type in NOT_OFFERED:
        return UNAVAILABLE, NOT_OFFERED[flood_type]
    rec = load(record_name(flood_type), root)
    if rec is None:
        return UNAVAILABLE, IN_PROGRESS
    return rec["outcome"], rec.get("reason") or "no reason recorded"


NOT_COMPUTED = "not computed in this run"


def outputs(mv: dict, root: str | None = None) -> dict:
    """Every flood type with no value: what its record says, before (or without) a computation for the area
    (analysis/flood_area.py)."""
    out = {}
    for fid, t in C.FLOOD_TAXONOMY.items():
        m = t["module"]
        status, reason = status_of(m, root)
        rec = None if m in NOT_OFFERED else load(record_name(m), root)
        out[m] = C.absent(
            "unavailable", reason=reason if status == UNAVAILABLE else NOT_COMPUTED, validation_status=UNAVAILABLE,
            data_sources=["none: no score is computed for this type"], model_version=mv,
            flood_type=fid, tier=None, spatial=False, offered=m not in NOT_OFFERED,
            record=summary(rec, root) if rec else None, also=also(m, root))
    return out


def current(module: str, o: dict, root: str | None = None) -> bool:
    """Was this stored output computed under the type's present record?"""
    rec = load(record_name(module), root)
    r = o.get("record") if isinstance(o, dict) else None
    want30 = (summary(rec, root).get("record_30m") or {}).get("result_sha256") if rec is not None else None
    return (rec is not None and isinstance(r, dict) and r.get("result_sha256") == rec["result_sha256"]
            and (r.get("record_30m") or {}).get("result_sha256") == want30
            and o.get("validation_status") in (rec["outcome"], UNAVAILABLE)
            and (o.get("value") is None or rec["outcome"] in (VALIDATED, BASELINE)))


_LEGACY_FLOOD_BLOCKS = ("flood_assessment", "risk")


def withdraw(result: dict, root: str | None = None) -> dict:
    """A stored result as it may be served today: every flood score, tier and
    map written by an earlier version is replaced by the type's current
    record. The file on disk is not modified."""
    out = C.relabel(result)
    groups = out.get("outputs")
    if isinstance(groups, dict) and "susceptibility" in groups:
        old = groups["susceptibility"] or {}
        fresh = outputs(out["model_version"], root)
        groups["susceptibility"] = {m: old[m] if current(m, old.get(m) or {}, root) else o for m, o in fresh.items()}
        out["maps"] = {k: v for k, v in (out.get("maps") or {}).items()
                       if not k.endswith("_susceptibility")}
        out["validation_summary"] = C.label_summary(out)
    if isinstance(out.get("susceptibility"), dict):              # legacy 7-class result
        out["susceptibility"] = {
            k: {"status": UNAVAILABLE, "reason": status_of(k, root)[1],
                # the legacy pipeline's own "retired" label stays: it is worse
                "validation_status": ("retired" if isinstance(v, dict)
                                      and v.get("validation_status") == "retired" else UNAVAILABLE)}
            for k, v in out["susceptibility"].items()}
    for k in _LEGACY_FLOOD_BLOCKS:
        if isinstance(out.get(k), dict):
            out[k] = {"status": UNAVAILABLE, "reason": IN_PROGRESS,
                      "validation_status": out[k].get("validation_status", UNAVAILABLE)}
    tc = out.get("terrain_context")
    for holder, key in ((out, "relative_elevation_proxy"), (tc, "relative_elevation_proxy")):
        if isinstance(holder, dict) and isinstance(holder.get(key), dict):
            holder[key] = {"status": UNAVAILABLE, "score": None, "reason": IN_PROGRESS,
                           "validation_status": holder[key].get("validation_status", UNAVAILABLE)}
    return out
