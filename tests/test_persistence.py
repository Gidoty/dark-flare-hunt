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


def test_regional_outage_months_do_not_break_persistence_window():
    # Pattern seen in real FIRMS data: busy, tapering to low activity, an outage period when most
    # flares are unseen regionally, then sustained zero. The outage must not count against persistence.
    nights = series([16, 21, 16, 12, 12, 4, 4, 4, 0, 0, 0, 0, 0, 0, 0, 0])
    ok = series([True] * 5 + [True, False, False, False, False, True, True, True, True, True, True])
    tl = site_timeline(nights, ok, **KW)
    assert tl["in_gap"].iloc[10:].all() and not tl["in_gap"].iloc[:10].any()


def test_non_persistent_site_still_not_dark_with_outages():
    nights = series([0] * 14)
    ok = series([True] * 5 + [False] * 3 + [True] * 6)
    assert not site_timeline(nights, ok, **KW)["in_gap"].any()


def test_established_gap_continues_across_outage_until_heat_returns():
    nights = series([16, 21, 16, 12, 12, 4, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    ok = series([True] * 11 + [False] + [True] + [False] + [True, True])
    tl = site_timeline(nights, ok, **KW)
    # later short runs (months 12, 14-15) stay in the gap because it was established earlier
    assert tl["in_gap"].iloc[7:11].all() and tl["in_gap"].iloc[12] and tl["in_gap"].iloc[14:].all()
    assert not tl["in_gap"].iloc[11] and not tl["in_gap"].iloc[13]       # outage months neutral


def test_gap_ends_when_heat_returns_and_short_later_quiet_is_not_a_gap():
    nights = series([8] * 7 + [0, 0, 0, 0] + [9, 9] + [0, 0] + [8] * 3)
    tl = site_timeline(nights, series([True] * 18), **KW)
    assert tl["in_gap"].iloc[7:11].all()
    assert not tl["in_gap"].iloc[11:13].any() and not tl["in_gap"].iloc[13:15].any()
