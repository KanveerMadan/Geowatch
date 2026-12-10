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
# Untested context, never a score: a warning where the area meets a fixed condition (analysis/flood_context.py).
CONTEXT = ("embankment_dam_breach", "tsunami")
CONTEXT_REASON = "untested context, not a score"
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
V3_TYPES = ("ice_jam", "embankment_dam_breach")
V3_PROTOCOL = "FLOOD_V3_PLAN.md"
V3_RECORD_URL = "https://github.com/KanveerMadan/Geowatch/blob/flood-v3-results/results_v3/{}.json"
V3_METHOD = {"ice_jam": "Ice jam: plain elevation passed at 250 m (4 floods); it is not mapped separately."}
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
V30M_TYPES = ("fluvial", "waterlogging", "coastal", "flash_flood", "pluvial", "snowmelt", "ice_jam",
              "embankment_dam_breach")
V30M_PROTOCOL = "FLOOD_30M_PLAN.md"
V30M_RECORD_URL = "https://github.com/KanveerMadan/Geowatch/blob/flood-30m-results/results_30m/{}.json"
# Types whose earlier pass was on 250 m cells (v1 GFD boxes, v2, v2.1, v3). M2 and M3 were tested on 30 m cells in
# 8 km boxes, so they have no 250 m pass to fall back on.
PROVEN_250M = ("fluvial", "flash_flood", "coastal", "snowmelt", "ice_jam")
NEIGHBOURHOOD = "neighbourhood-scale ranking (proven at 250 m, not at 30 m)"
# Owner decision (9 Dec 2026): M3 keeps its first record (results/waterlogging.json), tested on 30 m cells in 8 km
# boxes, while its 30 m record is unavailable.
FALLBACK = {**{t: NEIGHBOURHOOD for t in PROVEN_250M},
            "waterlogging": "validated on 30 m cells in 8 km areas; not tested in 2 km areas"}
# FLOOD_30M_B_PLAN.md (part B): a type whose part B record passed moves to 30 m. It ships the model only when the
# record says so (it beat the baseline on the mean and on a strict majority of events), else the baseline. A failed
# part B record leaves the type where it was, labelled.
V30MB_TYPES = ("fluvial", "coastal", "flash_flood")
V30MB_PROTOCOL = "FLOOD_30M_B_PLAN.md + amendments 1, 2 and 3"
V30MB_RECORD_URL = "https://github.com/KanveerMadan/Geowatch/blob/master/results_30m_b/{}.json"
# Owner decision: M2 ships plain elevation at 30 m. Its record is unchanged.
SHIPS = {"pluvial": "baseline"}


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


def v30mb_dir(root: str | None = None) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(root or RESULTS_DIR)), "results_30m_b")


def load_30mb(flood_type: str, root: str | None = None) -> dict | None:
    """The type's part B record, or None."""
    r = _read(os.path.join(v30mb_dir(root), f"{flood_type}.json"), flood_type)
    return r if r is not None and r.get("protocol") == V30MB_PROTOCOL else None


def v3_dir(root: str | None = None) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(root or RESULTS_DIR)), "results_v3")


def load(flood_type: str, root: str | None = None, v2: bool = True) -> dict | None:
    """The type's record, or None. A record that is unreadable, is for another
    type, has an unknown outcome or fails its own hash counts as no record.
    With v2 (the app): a `validated` v2.1 or v2 record of the type takes the v1 record's place (v2.1 first), a v3
    record of a v3 type takes it whatever its outcome, then the 30 m record decides (FLOOD_30M_PLAN.md §6), and a
    passed part B record comes first of all."""
    earlier = _earlier(flood_type, root, v2)
    if not v2 or flood_type not in V30M_TYPES:
        return earlier
    rb = load_30mb(flood_type, root)
    if rb is not None and rb["outcome"] in (VALIDATED, BASELINE):
        return rb
    r30 = load_30m(flood_type, root)
    if r30 is None or r30["outcome"] in (VALIDATED, BASELINE):
        return r30 or earlier
    if flood_type in FALLBACK and earlier is not None and earlier["outcome"] in (VALIDATED, BASELINE):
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
    """For an earlier record shown because its 30 m record failed (§6), the latest 30 m record in brief; else None."""
    if not rec or is_v30m(rec) or is_v30mb(rec) or rec.get("type") not in FALLBACK:
        return None
    r30 = load_30mb(rec["type"], root) or load_30m(rec["type"], root)
    if r30 is None or r30["outcome"] in (VALIDATED, BASELINE):
        return None
    url = V30MB_RECORD_URL if is_v30mb(r30) else V30M_RECORD_URL
    return {"label": FALLBACK[rec["type"]], "outcome": r30["outcome"], "reason": r30.get("reason"),
            "result_sha256": r30["result_sha256"], "url": url.format(r30["type"])}


def is_v2(rec: dict | None) -> bool:
    return bool(rec) and rec.get("protocol") == V2_PROTOCOL


def is_v21(rec: dict | None) -> bool:
    return bool(rec) and rec.get("protocol") == V21_PROTOCOL


def is_v30m(rec: dict | None) -> bool:
    return bool(rec) and rec.get("protocol") == V30M_PROTOCOL


def is_v30mb(rec: dict | None) -> bool:
    return bool(rec) and rec.get("protocol") == V30MB_PROTOCOL


def ships(rec: dict) -> str:
    """What a passed record ships: "model" or "baseline"."""
    if rec["outcome"] == BASELINE:
        return "baseline"
    return SHIPS.get(rec["type"]) or rec.get("ships") or "model"


def strength(rec: dict) -> str | None:
    """How much a passed record rests on: by its number of test events (one per cluster)."""
    if rec["outcome"] not in (VALIDATED, BASELINE):
        return None
    n = rec.get("n_events") or 0
    return "validated" if n >= 5 else f"validated, few events (n = {n})"


def wins(rec: dict) -> int | None:
    """Test events where the trained method beat its baseline."""
    ev = [e for e in rec.get("events") or [] if isinstance(e, dict)]
    pairs = [(e.get("method_auc", e.get("candidate_auc")), e.get("baseline_auc", e.get("elevation_auc"))) for e in ev]
    if not pairs or any(a is None or b is None for a, b in pairs):
        return None
    return sum(a > b for a, b in pairs)


def ship_note(rec: dict) -> str | None:
    """Why a validated method ships its baseline instead (owner decision for M2; the part B rule otherwise)."""
    if rec["outcome"] != VALIDATED or ships(rec) != "baseline":
        return None
    w = wins(rec)
    return (f"the trained model beat elevation on {w} of {rec['n_events']} test events; no evidence it beats elevation"
            if rec["type"] == "pluvial" else f"the model beat the baseline on {w} of {rec['n_events']} test events, "
            "not a strict majority, so the baseline ships")


def is_v3(rec: dict | None) -> bool:
    return bool(rec) and rec.get("protocol") == V3_PROTOCOL


def version(root: str | None = None) -> str:
    """Hash of every record present, so a new record is a new result version."""
    names = {record_name(t["module"]) for t in C.FLOOD_TAXONOMY.values()} | {n for n, _ in ALSO.values()}
    v = {n: (load(n, root) or {}).get("result_sha256") for n in sorted(names)}
    v30 = {n: (load_30m(n, root) or {}).get("result_sha256") for n in V30M_TYPES}
    vb = {n: (load_30mb(n, root) or {}).get("result_sha256") for n in V30MB_TYPES}
    key = v if not any(v30.values()) else {"records": v, "records_30m": v30}
    return C.sha256_json(key if not any(vb.values()) else {"before": key, "records_30m_b": vb})


def summary(rec: dict, root: str | None = None) -> dict:
    """What an output carries of its record."""
    m = rec.get("means")
    if (is_v2(rec) or is_v21(rec) or is_v3(rec) or is_v30m(rec) or is_v30mb(rec)) and m:   # the app reads these
        m = {"candidate": m["method"], "baseline": m.get("elevation", m.get("baseline"))}
    url = (V30MB_RECORD_URL if is_v30mb(rec) else V30M_RECORD_URL if is_v30m(rec) else V3_RECORD_URL if is_v3(rec)
           else V21_RECORD_URL if is_v21(rec) else V2_RECORD_URL if is_v2(rec) else RECORD_URL)
    out = {"type": rec["type"], "outcome": rec["outcome"], "reason": rec.get("reason"),
           "n_events": rec.get("n_events"), "means": m, "result_sha256": rec["result_sha256"],
           "url": url.format(rec["type"]), "strength": strength(rec)}
    if rec["outcome"] in (VALIDATED, BASELINE) and rec["type"] != "debris_flow_glof":     # a scenario ships no choice
        out["ships"] = ships(rec)
        if ship_note(rec):
            out["ship_note"] = ship_note(rec)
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
    if flood_type in CONTEXT:
        return UNAVAILABLE, CONTEXT_REASON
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
        if m in CONTEXT:
            out[m] = C.absent("not_applicable", reason=CONTEXT_REASON, validation_status=UNAVAILABLE,
                              data_sources=["none: no score is computed for this type"], model_version=mv,
                              flood_type=fid, tier=None, spatial=False, offered=False, context=None)
            continue
        rec = load(record_name(m), root)
        out[m] = C.absent(
            "unavailable", reason=reason if status == UNAVAILABLE else NOT_COMPUTED, validation_status=UNAVAILABLE,
            data_sources=["none: no score is computed for this type"], model_version=mv,
            flood_type=fid, tier=None, spatial=False, offered=True,
            record=summary(rec, root) if rec else None, also=also(m, root))
    return out


def current(module: str, o: dict, root: str | None = None) -> bool:
    """Was this stored output computed under the type's present record? A context note has no record: it stands."""
    if module in CONTEXT:
        return isinstance(o, dict) and "context" in o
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
