"""
§3 and §5 step 2, part 1: every candidate event from the §3 sources, with its type (v1's keyword groups), date,
position and every exclusion reason. Metadata only: no label is read here.

    python -m validation.v30m.events        -> ~/.cache/geowatch/validation_30m/candidates.json
"""
from __future__ import annotations

import glob
import json
import os
import re

from validation import protocol as P1
from validation.v30m import ems_client as C
from validation.v30m import protocol as P

KURO = os.path.join(P.CACHE, "src", "kurosiwo", "polygons")
S1F = os.path.join(P.CACHE, "src", "sen1floods11", "meta.geojson")
V1_EMS = os.path.join(P1.CACHE, "ems")


def _point(wkt):
    m = re.match(r"POINT \(([-0-9.e]+) ([-0-9.e]+)\)", wkt or "")
    return (float(m.group(1)), float(m.group(2))) if m else None


def used_codes():
    """{EMSR code: [where]} of the activations used in rounds 1-3 or v1-v3 (protocol CHOICE)."""
    out = {}

    def add(c, where):
        out.setdefault(c.upper(), set()).add(where)
    reg = json.load(open(os.path.join(P1.MANIFESTS, "registry.json")))["units"]
    for r in reg:
        for c in re.findall(r"(?i)emsr\d+", r["id"]):
            add(c, f"development registry ({r['src']})")
    for d in P.ROUND3_USED_DIRS:
        for _, dn, fn in os.walk(os.path.expanduser(d)):
            for n in dn + fn:
                for c in re.findall(r"(?i)emsr\d+", n):
                    add(c, "round 2-3 reference label")
    for f in sorted(glob.glob(os.path.join(P.ROOT, "data", "validation", "manifests*", "*.json"))):
        if "manifests_30m" in f:
            continue
        d = json.load(open(f))
        for r in d.get("records", []) if isinstance(d, dict) else []:
            if r.get("status") in P.USED_STATUSES:
                for c in re.findall(r"(?i)emsr\d+", str(r.get("id", ""))):
                    add(c, f"{os.path.basename(os.path.dirname(f))} ({r['status']})")
    return {k: sorted(v) for k, v in out.items()}


def ems_type(code):
    """(event type, where it came from, event date, dashboard record or None)."""
    d = C.dashboard(code)
    v1p = os.path.join(V1_EMS, f"{code}.json")
    if d is None and os.path.exists(v1p):
        d = (json.load(open(v1p)).get("results") or [None])[0]
        src = "dashboard record cached by v1"
    else:
        src = "dashboard record (public)"
    pg = C.page(code)
    if d is not None and d.get("category"):
        return f"{d['category']}: {d.get('subCategory') or ''}", src, (d.get("eventTime") or "")[:10] or None, d, pg
    return pg["event_type"], "public page (no subcategory)", None, None, pg


def v1_event_time():
    p = os.path.join(V1_EMS, "list.json")
    return {a["code"]: a["eventTime"][:10] for a in json.load(open(p))["results"]} if os.path.exists(p) else {}


def assign(etype, name, reason):
    """(groups, rain_text, ice_text) by v1's keyword groups on the event type, v1's M2 text rule and v3's ice rule."""
    groups = P.groups_of(etype)
    text = f"{etype or ''} {name or ''} {reason or ''}".lower()
    return groups, [k for k in P.M2_KEYWORDS if k in text], [k for k in P.ICE_TEXT if k in text]


def type_of(groups, ice):
    if len(groups) > 1:
        return "compound", None
    if len(groups) == 1:
        return P.GROUP_TYPE[groups[0]], None
    if ice:
        return "ice_jam", None
    return None, "cause matches no group"


def ems_events(used):
    v1t = v1_event_time()
    out = []
    for a in C.activations():
        code = a["code"]
        if a["category"]["slug"] not in P.EMS_CATEGORIES or not code.startswith("EMSR"):
            continue
        if int(a["activationTime"][:4]) < P.EMS_FROM_YEAR:
            continue
        etype, tsrc, etime, _, pg = ems_type(code)
        date = etime or v1t.get(code) or a["activationTime"][:10]
        groups, rain, ice = assign(etype, a.get("name"), pg["reason"])
        ty, why = type_of(groups, ice)
        reasons = []
        if code in used:
            reasons.append("used before: " + "; ".join(used[code]))
        if not pg["products"]:
            reasons.append("no product zip on the public page")
        out.append({"id": f"ems_{code.lower()}", "source": "Copernicus EMS", "code": code, "name": a.get("name"),
                    "date": [date, date], "date_source": "event time" if (etime or code in v1t) else "activation time",
                    "centre": _point(a.get("centroid")), "event_type": etype, "event_type_source": tsrc,
                    "groups": groups, "rain_text": rain, "ice_text": ice, "type": ty,
                    "type_reason": why, "url": C.PAGE.format(code=code), "n_products": len(pg["products"]),
                    "reasons": reasons})
    return out


def kuro_events(used, ems):
    by = {e["code"]: e for e in ems}
    out = []
    for d in sorted(os.listdir(KURO)):
        m = re.match(r"(EMSR\d+)_(.*)", d)
        code = m.group(1)
        e = by.get(code)
        row = {"id": f"kuro_{code.lower()}", "source": "Kuro Siwo", "code": code, "folder": d,
               "url": f"https://github.com/Orion-AI-Lab/KuroSiwo-annotations/tree/main/polygons/{d}", "reasons": []}
        if e is None:
            row.update(type=None, type_reason="no cause field: not a Copernicus EMS Rapid Mapping flood or storm "
                                              "activation in the public list", groups=[], rain_text=[], ice_text=[])
            row["reasons"].append(row["type_reason"])
        else:
            row.update({k: e[k] for k in ("name", "date", "date_source", "centre", "event_type", "event_type_source",
                                          "groups", "rain_text", "ice_text", "type", "type_reason")})
            row["reasons"] += [x for x in e["reasons"] if x.startswith("used before")]
        out.append(row)
    return out


def sen1floods11_events():
    out = []
    for f in json.load(open(S1F))["features"]:
        p = f["properties"]
        out.append({"id": f"s1f11_{p['location'].lower()}", "source": "Sen1Floods11", "name": p["location"],
                    "date": [p["s1_date"].replace("/", "-")] * 2, "type": None,
                    "type_reason": "no cause field (Sen1Floods11's metadata has location, dates and orbit only)",
                    "reasons": ["no cause field (Sen1Floods11's metadata has location, dates and orbit only)"]})
    return out


def other_sources():
    """Sources that give no candidate event, each with its reason (decided from metadata and rules alone)."""
    return {
        "GFM": "GFM is allowed for river only and has no cause field; it labels river events named by another "
               "source, and no allowed source names a river event: v1's river keywords are 'heavy rain' and 'monsoon', "
               "and no EMS event type contains them (EMS types such as 'Flood: Riverine flood' match no group)",
        "FloodNet": "v1's rules exclude every FloodNet storm: every FloodNet sensor box is a round-3 New York box "
                    "(development registry), and a 2 km box cannot hold 50 flooded sensor cells",
    }


def build():
    used = used_codes()
    ems = ems_events(used)
    kuro = kuro_events(used, ems)
    s1f = sen1floods11_events()
    from validation.v30m import plains
    pl = plains.events() if os.path.exists(plains.OUT) else []
    out = {"used_codes": used, "ems": ems, "kuro_siwo": kuro, "sen1floods11": s1f, "plains": pl,
           "no_candidates": other_sources()}
    os.makedirs(P.CACHE, exist_ok=True)
    json.dump(out, open(os.path.join(P.CACHE, "candidates.json"), "w"), indent=1, sort_keys=True)
    import collections
    for k in ("ems", "kuro_siwo", "plains"):
        rows = out[k]
        ok = [r for r in rows if not r["reasons"]]
        print(k, len(rows), "not excluded:", len(ok),
              "types:", dict(collections.Counter(r["type"] for r in ok)),
              "rain text:", sum(bool(r["rain_text"]) for r in ok))
    return out


if __name__ == "__main__":
    build()
