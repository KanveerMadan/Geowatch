"""
The only source of flood results (FLOOD_FINAL_PLAN.md).

A flood type shows a score only when `results/<type>.json` holds a signed
record whose outcome is `validated` or `validated_baseline`. Everything else
-- no record yet, a record that failed its bar, a record that does not match
its own hash -- is `unavailable` with a reason and no value, tier or map.
Missing evidence is never a score.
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


def record_sha256(record: dict) -> str:
    """The hash a record is signed with: its own content without the signature."""
    body = {k: v for k, v in record.items() if k != "result_sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode()).hexdigest()


def load(flood_type: str, root: str | None = None) -> dict | None:
    """The type's record, or None. A record that is unreadable, is for another
    type, has an unknown outcome or fails its own hash counts as no record."""
    path = os.path.join(root or RESULTS_DIR, f"{flood_type}.json")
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


def version(root: str | None = None) -> str:
    """Hash of every record present, so a new record is a new result version."""
    return C.sha256_json({t["module"]: (load(t["module"], root) or {}).get("result_sha256")
                          for t in C.FLOOD_TAXONOMY.values()})


def status_of(flood_type: str, root: str | None = None) -> tuple:
    """(status, reason) for one type, from its record alone."""
    if flood_type in NOT_OFFERED:
        return UNAVAILABLE, NOT_OFFERED[flood_type]
    rec = load(flood_type, root)
    if rec is None:
        return UNAVAILABLE, IN_PROGRESS
    return rec["outcome"], rec.get("reason") or "no reason recorded"


def outputs(mv: dict, root: str | None = None) -> dict:
    """Every flood type as a contract output. No record is served as a score
    here: a passed type is computed for the area by the code that ships it
    (step 4), and until then it has no value either."""
    out = {}
    for fid, t in C.FLOOD_TAXONOMY.items():
        status, reason = status_of(t["module"], root)
        out[t["module"]] = C.absent(
            "unavailable", reason=reason, validation_status=UNAVAILABLE,
            data_sources=["none: no score is computed for this type"], model_version=mv,
            flood_type=fid, tier=None, spatial=False,
            offered=t["module"] not in NOT_OFFERED)
    return out


_LEGACY_FLOOD_BLOCKS = ("flood_assessment", "risk")


def withdraw(result: dict, root: str | None = None) -> dict:
    """A stored result as it may be served today: every flood score, tier and
    map written by an earlier version is replaced by the type's current
    record. The file on disk is not modified."""
    out = C.relabel(result)
    groups = out.get("outputs")
    if isinstance(groups, dict) and "susceptibility" in groups:
        groups["susceptibility"] = outputs(out["model_version"], root)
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
