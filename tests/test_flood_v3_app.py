"""FLOOD_V3_PLAN.md step 7: the app reads the v3 records (analysis/flood_records.py)."""
import os


# ── step 7: the app reads the v3 records for the three v3 types only ──
def _copy_records(tmp_path):
    import shutil
    from analysis import flood_records as R
    root = tmp_path / "results"
    shutil.copytree(R.RESULTS_DIR, root)
    for d in ("results_v2", "results_v3"):
        shutil.copytree(os.path.join(os.path.dirname(R.RESULTS_DIR), d), tmp_path / d)
    return str(root)


def test_app_reads_v3_records_for_the_v3_types(tmp_path):
    from analysis import flood_records as R
    root = _copy_records(tmp_path)
    assert R.status_of("compound", root)[0] == "unavailable"
    assert R.load("compound", root)["protocol"] == "FLOOD_V3_PLAN.md"
    assert R.load("ice_jam", root)["outcome"] == "validated_baseline"
    assert R.summary(R.load("embankment_dam_breach", root))["url"].endswith("flood-v3-results/results_v3/embankment_dam_breach.json")
    a = R.also("snowmelt_ice_jam", root)
    assert a.startswith("Ice jam: validated_baseline") and "plain elevation" in a and "results_v3/ice_jam.json" in a
    # v1 / v2 types are untouched; the v1 records themselves still load without the overlay
    assert R.load("snowmelt", root).get("protocol") != "FLOOD_V3_PLAN.md"
    assert R.load("ice_jam", root, v2=False)["outcome"] == "unavailable"


def test_a_tampered_v3_record_is_ignored(tmp_path):
    import json
    from analysis import flood_records as R
    root = _copy_records(tmp_path)
    p = tmp_path / "results_v3" / "ice_jam.json"
    r = json.loads(p.read_text())
    r["outcome"] = "validated"
    p.write_text(json.dumps(r))
    assert R.load("ice_jam", root).get("protocol") != "FLOOD_V3_PLAN.md"      # falls back to the v1 record
