"""Monthly VIIRS detection timeline, persistence and sustained-gap logic (pure functions)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def month_index(start: str, end: str) -> pd.PeriodIndex:
    return pd.period_range(pd.Period(start, "M"), pd.Period(end, "M"), freq="M")


def monthly_nights(matched: pd.DataFrame, site_ids, months: pd.PeriodIndex) -> pd.DataFrame:
    """Distinct detection nights per site-month (SNPP and NOAA-20 hits on one night count once).

    matched needs columns site_id, acq_date. Returns DataFrame indexed by month, one column per site,
    zeros where there were no detections.
    """
    out = pd.DataFrame(0, index=months, columns=list(site_ids), dtype=int)
    if matched.empty:
        return out
    m = matched[["site_id", "acq_date"]].drop_duplicates().copy()
    m["month"] = pd.to_datetime(m["acq_date"]).dt.to_period("M")
    counts = m.groupby(["month", "site_id"]).size().unstack(fill_value=0)
    counts = counts.reindex(index=months, columns=list(site_ids), fill_value=0)
    return counts.astype(int)


def region_assessable(control_nights: pd.DataFrame, active_min_nights: int, min_share: float) -> pd.Series:
    """A month is regionally assessable if enough control flares were seen at all.

    If most known-active flares vanish in the same month, the cause is regional (cloud, sensor
    outage, data gap), not a site shutdown, so no site-level gap may be declared in that month.
    """
    if control_nights.shape[1] == 0:
        return pd.Series(False, index=control_nights.index)
    share = (control_nights >= active_min_nights).mean(axis=1)
    return share >= min_share


def site_timeline(nights: pd.Series, assessable: pd.Series, *, active_min_nights: int,
                  window: int, min_active: int, gap_min: int) -> pd.DataFrame:
    """Per-month flags for one site.

    persistent_before[m]: in the `window` months before m, >= min_active months were active.
    in_gap[m]: m belongs to a run of >= gap_min consecutive months that are all assessable and
               inactive, and the run was preceded by a persistent window.
    """
    idx = nights.index
    active = (nights >= active_min_nights).to_numpy()
    ok = assessable.reindex(idx).fillna(False).to_numpy()
    n = len(idx)
    pers_before = np.zeros(n, bool)
    for i in range(n):
        if i >= window:
            pers_before[i] = active[i - window:i].sum() >= min_active
    in_gap = np.zeros(n, bool)
    run_start_persistent = False
    i = 0
    while i < n:
        if ok[i] and not active[i]:
            j = i
            while j < n and ok[j] and not active[j]:
                j += 1
            if (j - i) >= gap_min and pers_before[i]:
                in_gap[i:j] = True
            i = j
        else:
            i += 1
    return pd.DataFrame(
        {"nights": nights.to_numpy(), "active": active, "region_assessable": ok,
         "persistent_before": pers_before, "in_gap": in_gap},
        index=idx)


def summarize_gap(tl: pd.DataFrame) -> dict:
    """First sustained gap in the timeline: start, length, and whether heat resumed afterwards."""
    g = tl["in_gap"].to_numpy()
    if not g.any():
        return {"has_gap": False, "gap_start": None, "gap_months": 0, "gap_resolved": None}
    i = int(np.argmax(g))
    j = i
    while j < len(g) and g[j]:
        j += 1
    resolved = bool(tl["active"].to_numpy()[j:].any()) if j < len(g) else False
    return {"has_gap": True, "gap_start": str(tl.index[i]), "gap_months": int(j - i),
            "gap_resolved": resolved}
