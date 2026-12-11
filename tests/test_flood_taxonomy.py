"""The flood types: every type has an output with a label under
outputs.susceptibility, even when nothing computes it. M9 compound and M10
groundwater are gone; M7 and M11 are context notes, never scores."""
from analysis import contract as C
from analysis import hazards as H

MV = C.model_version({"producer": "abc"}, commit={"commit": "deadbeef", "dirty": False,
                                                  "diff_sha256": None})


def test_every_type_is_an_unavailable_output_until_it_has_a_record(tmp_path):
    hz = H.hazard_outputs(MV, str(tmp_path))
    assert list(C.FLOOD_TAXONOMY) == ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M11"]
    assert set(hz) == {t["module"] for t in C.FLOOD_TAXONOMY.values()} | {"ice_jam"} and len(hz) == 10
    assert not {"compound", "groundwater"} & set(hz)
    assert C.check_result({"model_version": MV, "outputs": {"susceptibility": hz}}) == 10
    for m, o in hz.items():
        assert o["value"] is None and o["tier"] is None, m
        assert o["validation_status"] == "unavailable", m
        assert o["status"] == ("not_applicable" if m in ("embankment_dam_breach", "tsunami") else "unavailable"), m
    assert hz["fluvial"]["reason"] == "validation in progress"
    for m in ("embankment_dam_breach", "tsunami"):
        assert hz[m]["reason"] == "untested context, not a score" and hz[m]["offered"] is False
        assert hz[m]["context"] is None and "record" not in hz[m]
