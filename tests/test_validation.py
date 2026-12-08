import pandas as pd

from dfh.validate import compare, summarize, wilson


def test_viirs_near_window():
    s2 = pd.DataFrame({"site_id": ["a", "a", "a"], "date": ["2025-01-10", "2025-01-20", "2025-02-01"],
                       "assessable": [True, True, True], "hot": [True, False, False]})
    nights = pd.DataFrame({"site_id": ["a"], "acq_date": ["2025-01-11"]})
    d = compare(s2, nights, 1)
    assert d.viirs_near.tolist() == [True, False, False]


def test_unassessable_scenes_excluded():
    s2 = pd.DataFrame({"site_id": ["a", "a"], "date": ["2025-01-10", "2025-01-12"],
                       "assessable": [False, True], "hot": [None, False]})
    d = compare(s2, pd.DataFrame({"site_id": [], "acq_date": []}), 1)
    assert len(d) == 1


def test_summary_counts_and_rates():
    d = pd.DataFrame({"viirs_near": [True, True, True, False, False], "hot": [True, True, False, False, True]})
    s = summarize(d)
    assert (s["viirs_heat_and_s2_hot"], s["viirs_heat_and_s2_not_hot"]) == (2, 1)
    assert (s["no_viirs_heat_and_s2_hot"], s["no_viirs_heat_and_s2_not_hot"]) == (1, 1)
    assert s["s2_hit_rate_when_viirs_heat"] == 0.667 and s["overall_agreement"] == 0.6


def test_wilson_interval_bounds():
    lo, hi = wilson(3, 3)
    assert 0.4 < lo < 1 and hi == 1
    assert wilson(0, 0) is None
