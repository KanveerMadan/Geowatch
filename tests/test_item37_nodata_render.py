"""Item 37 (C22): no-data must not collide with real values. It has its own
render state (transparent), carried from the ingestion observation mask to
the rendered map, and is never a colour on the susceptibility scale."""
import numpy as np

from analysis.rasters import NODATA_RENDER, TIER_COLOURS, legend, render_rgba


def test_nodata_is_transparent_and_zero_is_a_tier_colour():
    rgba = render_rgba(np.array([[np.nan, 0.0, 0.99, 1.0]]))
    assert tuple(rgba[0, 0]) == (0, 0, 0, 0)
    assert tuple(rgba[0, 1]) == (*TIER_COLOURS["very_low"], 255)
    assert tuple(rgba[0, 2]) == (*TIER_COLOURS["very_high"], 255)
    assert tuple(rgba[0, 3]) == (*TIER_COLOURS["very_high"], 255)


def test_nodata_state_is_not_any_tier():
    lg = legend()
    tiers = {tuple(t["rgba"]) for t in lg["tiers"]}
    assert tuple(lg["nodata"]["rgba"]) not in tiers
    assert lg["nodata"]["rgba"][3] == 0 and all(t["rgba"][3] == 255 for t in lg["tiers"])
    assert NODATA_RENDER["label"] == lg["nodata"]["label"]


