import pandas as pd

from dfh.persistence import (monthly_nights, month_index, region_assessable, site_timeline,
                             summarize_gap)

KW = dict(active_min_nights=2, window=6, min_active=5, gap_min=3)


def series(vals, start="2024-01"):
    idx = pd.period_range(start, periods=len(vals), freq="M")
    return pd.Series(vals, index=idx)


def test_monthly_nights_counts_distinct_nights_once():
    months = month_index("2025-01", "2025-03")
    matched = pd.DataFrame({"site_id": ["a", "a", "a", "a"],
                            "acq_date": ["2025-01-02", "2025-01-02", "2025-01-05", "2025-03-01"]})
    n = monthly_nights(matched, ["a", "b"], months)
    assert list(n["a"]) == [2, 0, 1] and list(n["b"]) == [0, 0, 0]


def test_persistent_then_gap_flagged():
    nights = series([8] * 8 + [0, 0, 0, 0] + [0] * 0)
    ok = series([True] * 12)
    tl = site_timeline(nights, ok, **KW)
    assert tl["in_gap"].tolist() == [False] * 8 + [True] * 4
    s = summarize_gap(tl)
    assert s["has_gap"] and s["gap_start"] == "2024-09" and s["gap_months"] == 4 and s["gap_resolved"] is False


def test_short_gap_not_flagged():
    nights = series([8] * 8 + [0, 0] + [7, 7])
    tl = site_timeline(nights, series([True] * 12), **KW)
    assert not tl["in_gap"].any()


def test_never_persistent_site_is_not_dark():
    nights = series([0] * 12)
    tl = site_timeline(nights, series([True] * 12), **KW)
    assert not tl["in_gap"].any()


def test_regionally_unassessable_months_do_not_count_as_gap():
    nights = series([8] * 8 + [0, 0, 0, 0])
    ok = series([True] * 8 + [True, False, True, True])  # middle month is a regional outage
    tl = site_timeline(nights, ok, **KW)
    assert not tl["in_gap"].any()  # runs are 1 and 2 months, broken by the outage


def test_gap_resolved_when_heat_returns():
    nights = series([8] * 7 + [0, 0, 0] + [6, 6])
    s = summarize_gap(site_timeline(nights, series([True] * 12), **KW))
    assert s["has_gap"] and s["gap_resolved"] is True


def test_region_assessable_share():
    idx = pd.period_range("2025-01", periods=2, freq="M")
    ctrl = pd.DataFrame({"a": [5, 0], "b": [4, 0], "c": [3, 5]}, index=idx)
    r = region_assessable(ctrl, active_min_nights=2, min_share=0.5)
    assert r.tolist() == [True, False]
