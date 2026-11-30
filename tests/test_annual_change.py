import base64
from datetime import date
from unittest.mock import patch

import numpy as np
import pytest

from analysis import annual_change as annual
from analysis.annual_pixels import BANDS, period

TODAY = date(2026, 11, 30)
YEARS = [2021, 2026]


def epoch(class_name):
    blank = np.zeros((2, 2), dtype="float32")
    x = {k: blank.copy() for k in BANDS + ["crop_days", "red", "green", "blue", "ndvi", "ndvi2",
                                             "foot", "foot_hi", "foot_lo", "density", "density_lo"]}
    x[class_name][:] = .97
    x["shrub_and_scrub"][:] = .03
    x["dw_n"] = blank + 12
    x["ndvi_n"] = blank + 12
    return x


def summary(a, b):
    return annual.summarize(a, b, np.full((2, 2), 100.), YEARS, TODAY)


def test_composite_and_crop_rule():
    a = epoch("bare")
    a["crop_days"][0] = [.24, .25]
    _, labels, _ = annual.land_state(a)
    assert list(labels[0]) == [4, 3]
    assert period(2021, TODAY) == ["2021-01-01", "2022-01-01"]
    assert period(2026, TODAY) == ["2025-11-01", "2026-11-01"]


def test_area_accounting_transitions_and_uncertainty():
    d = summary(epoch("trees"), epoch("built"))
    assert d["top"] == [{"before": "Trees", "after": "Built-up area", "area": .0004}]
    assert len(base64.b64decode(d["cells"])) == 16
    rows = {r["key"]: r for r in d["rows"]}
    assert "snow" not in rows and "wetland" not in rows
    assert rows["trees"]["clear"] and rows["trees"]["widths"][0] == pytest.approx(.000012)
    for i in range(2):
        assert sum(r["shares"][i] for r in rows.values() if "shares" in r) == pytest.approx(100)
    r = annual.row("trees", "Trees", "km²", [.5,.52], [.01,.02], "High", "")
    assert not r["clear"] and r["spread"] == pytest.approx(.03)


def test_absence_and_low_support():
    a, b = epoch("snow_and_ice"), epoch("flooded_vegetation")
    a["dw_n"][:] = 2
    a["foot"][:] = np.nan
    rows = {r["key"]: r for r in summary(a,b)["rows"]}
    assert {"snow", "wetland"} <= rows.keys()
    assert rows["snow"]["confidence"] == "Low" and "2021" in rows["snow"]["reason"]
    assert rows["buildings"]["values"] == [None, 0.]
    assert rows["buildings"]["delta"] is None
    assert summary(a,b)["top"] == []
    for k in ["ndvi", "ndvi2", "ndvi_n"]:
        a[k][:] = np.nan
    assert summary(a,b)["rows"][-3]["values"] == [None, 0.]
    a["water"][:] = np.nan
    assert summary(a,b)["rows"][0]["values"] == [None, None]


def test_pair_cache_includes_dates_and_version(tmp_path):
    a, b = epoch("trees"), epoch("water")
    args = ([77,28,77.01,28.01], YEARS, TODAY, "version-a", tmp_path)
    with patch.object(annual.pixels, "fetch", return_value=(a,b,np.ones((2,2)))) as fetch:
        assert annual.comparison(*args) == annual.comparison(*args)
        assert fetch.call_count == 1
        annual.comparison(*args[:3], "version-b", tmp_path)
        annual.comparison(args[0], YEARS, date(2026,12,1), "version-b", tmp_path)
        assert fetch.call_count == 3


def test_custom_years_use_idle_worker_and_cache_hits_do_not_queue(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    other_job = Event()
    a, b = epoch("water"), epoch("trees")
    args = ([77, 28, 77.01, 28.01], YEARS, TODAY, "v", tmp_path)
    with ThreadPoolExecutor(1) as pool, patch.object(annual.pixels, "fetch", return_value=(a,b,np.ones((2,2)))) as fetch:
        existing = pool.submit(other_job.wait, 2)
        with pytest.raises(annual.Busy):
            annual.comparison(*args, executor=pool, admit=lambda: None)
        other_job.set()
        existing.result()
        data = annual.comparison(*args, executor=pool, admit=lambda: None)
        assert annual.comparison(*args, executor=pool, admit=lambda: pytest.fail("cache miss")) == data
        assert fetch.call_count == 1
