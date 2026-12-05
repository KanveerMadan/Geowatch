"""
Copernicus EMS Rapid Mapping, public products (FLOOD_30M_PLAN.md §3 source 1, decisions log "EMS data source").

Copied from exp/flood-round3 (R39); only the URLs and the parsing changed. EMS moved to mapping.emergency.copernicus.eu.
The activation list and per-activation summaries are public JSON; the AOI/product dashboard JSON on
rapidmapping.emergency.copernicus.eu answers 403 for most activations, with or without the owner's EU Login, so it is
not used for products. Every activation page links its vector product zips on S3, with no login, for 2022+ and
pre-2022 activations alike: those zips are the EMS evidence. No login and no cookie is read.

    python -m validation.v30m.ems_client check      # step 1: the public product zips are reachable (prints OK / FAILED)
"""
from __future__ import annotations

import html
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile

SITE = "https://mapping.emergency.copernicus.eu"
LIST = SITE + "/activations/api/activations/?limit=100&offset={offset}"
SUMMARY = SITE + "/activations/api/activations/{code}/"
PAGE = SITE + "/activations/{code}/"
# The dashboard JSON (event subtype, AOI extents) is still public for some activations; used only for the event type.
DASHBOARD = "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code={code}"
CACHE = os.path.expanduser("~/.cache/geowatch/validation_30m/ems")
H = {"User-Agent": "research-client"}


def _get(url, tries=3, ok404=False):
    for k in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=180).read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404) and (ok404 or e.code == 403):
                return None
            if k == tries - 1:
                raise
        except Exception:          # noqa: BLE001
            if k == tries - 1:
                raise
        time.sleep(5 * (k + 1))


def _cached(name, url, ok404=False):
    p = os.path.join(CACHE, name)
    if os.path.exists(p):
        b = open(p, "rb").read()
        return None if b == b"<none>" else b
    b = _get(url, ok404=ok404)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p + ".tmp", "wb").write(b if b is not None else b"<none>")
    os.replace(p + ".tmp", p)
    time.sleep(0.3)
    return b


def activations():
    """Every activation in the public list (all categories)."""
    out, off = [], 0
    while True:
        j = json.loads(_cached(f"list/{off:05d}.json", LIST.format(offset=off)))
        out += j["results"]
        off += 100
        if not j.get("next"):
            return out


def summary(code):
    return json.loads(_cached(f"summary/{code}.json", SUMMARY.format(code=code)))


def dashboard(code):
    """The dashboard JSON record, or None where it is not public (HTTP 403)."""
    b = _cached(f"dashboard/{code}.json", DASHBOARD.format(code=code), ok404=True)
    if b is None:
        return None
    r = json.loads(b).get("results") or []
    return r[0] if r else None


def _text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def page(code):
    """{event_type, reason, activation_time, products: [{aoi, aoi_name, title, delivery, zip}]} from the public page."""
    t = _cached(f"page/{code}.html", PAGE.format(code=code)).decode("utf-8", "replace")
    flat = _text(re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S))
    m = re.search(r"Event type (.*?) Affected countries", flat)
    r = re.search(r"Activation Reason (.*?) Areas \d+ Products", flat)
    a = re.search(r"Activation time (\d\d)/(\d\d)/(\d{4})", flat)
    names = {k: _text(v) for k, v in re.findall(r'id="aoi-(\d+)-tab".*?>(.*?)</a>', t, flags=re.S)}
    prods = []
    for k, body in re.findall(r'<div class="tab-pane[^"]*"\s+id="aoi-(\d+)"(.*?)(?=<div class="tab-pane|<!-- /Tab|\Z)',
                              t, flags=re.S):
        for card in re.split(r'<div class="card mb-3">', body)[1:]:
            ti = re.search(r'<h5 class="card-title">(.*?)</h5>', card, flags=re.S)
            de = re.search(r"Delivery:\s*([0-9:\- ]+)", card)
            z = re.search(r'href="([^"]+_vector\.zip)"', card)
            if ti and z:
                prods.append({"aoi": int(k), "aoi_name": names.get(k), "title": _text(ti.group(1)),
                              "delivery": de.group(1).strip() if de else None, "zip": z.group(1)})
    return {"event_type": m.group(1) if m else None, "reason": r.group(1) if r else None,
            "activation_time": f"{a.group(3)}-{a.group(2)}-{a.group(1)}" if a else None, "products": prods}


def layers(zip_url, wanted):
    """{member name: bytes} of the zip members whose name contains one of `wanted` (shapefile parts and GeoJSON),
    cached under CACHE/zips/; the rest of the zip is not kept."""
    base = os.path.basename(zip_url)[:-4]
    d = os.path.join(CACHE, "zips", base)
    done = os.path.join(d, ".done")
    if os.path.exists(done) and set(wanted) - set(json.load(open(done))["wanted"]):
        os.remove(done)                                  # asked for a layer the cached copy did not keep
    if not os.path.exists(done):
        b = _get(zip_url)
        z = zipfile.ZipFile(io.BytesIO(b))
        os.makedirs(d, exist_ok=True)
        keep = [n for n in z.namelist() if any(w in os.path.basename(n) for w in wanted)
                and n.lower().endswith((".shp", ".shx", ".dbf", ".prj", ".cpg", ".json"))]
        for n in keep:
            open(os.path.join(d, os.path.basename(n)), "wb").write(z.read(n))
        import hashlib
        json.dump({"zip": zip_url, "zip_sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b),
                   "members": sorted(os.path.basename(n) for n in keep), "wanted": list(wanted)}, open(done, "w"))
        time.sleep(0.3)
    meta = json.load(open(done))
    return {n: os.path.join(d, n) for n in meta["members"]}, meta


def check():
    try:
        out = []
        for code in ("EMSR117", "EMSR640"):           # pre-2022 and 2022+ layouts
            p = page(code)
            zs = [x["zip"] for x in p["products"]]
            if not zs:
                raise RuntimeError(f"{code}: no product zip on the public page")
            req = urllib.request.Request(zs[0], headers=H, method="HEAD")
            st = urllib.request.urlopen(req, timeout=60).status
            if st != 200:
                raise RuntimeError(f"{code}: product zip HTTP {st}")
            out.append(f"{code} {len(zs)} zips")
        print("EMS OK: public product zips reachable;", "; ".join(out))
        return 0
    except Exception as e:          # noqa: BLE001
        print("EMS FAILED:", type(e).__name__, str(e)[:160])
        return 1


if __name__ == "__main__":
    raise SystemExit({"check": check}[(sys.argv[1:] or ["check"])[0]]())
