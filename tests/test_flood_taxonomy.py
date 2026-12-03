"""Flood round 4, step 0: the eleven flood types (docs/flood_taxonomy.md).
Every type has an output with a label under outputs.susceptibility, even
when nothing computes it."""
from analysis import contract as C
from analysis import hazards as H

MV = C.model_version({"producer": "abc"}, commit={"commit": "deadbeef", "dirty": False,
                                                  "diff_sha256": None})


def test_every_type_is_an_unavailable_output_until_it_has_a_record(tmp_path):
    hz = H.hazard_outputs(MV, str(tmp_path))
    assert list(C.FLOOD_TAXONOMY) == [f"M{i}" for i in range(1, 12)]
    assert set(hz) == {t["module"] for t in C.FLOOD_TAXONOMY.values()} and len(hz) == 11
    assert C.check_result({"model_version": MV, "outputs": {"susceptibility": hz}}) == 11
    for m, o in hz.items():
        assert o["value"] is None and o["tier"] is None, m
        assert o["status"] == o["validation_status"] == "unavailable", m
    assert hz["fluvial"]["reason"] == "validation in progress"
    assert "not measurable" in hz["groundwater"]["reason"]
    assert hz["tsunami"]["reason"] == "out of scope"
