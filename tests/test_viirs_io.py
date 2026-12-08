"""Parsing and request-planning logic only. No FIRMS data is invented or stored."""
from datetime import date

import pandas as pd
import pytest

from dfh.viirs import FirmsError, parse_csv, plan_requests

GOOD = ("latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,"
        "version,bright_ti5,frp,daynight\n5.1,6.9,340.1,0.4,0.4,2025-01-01,0100,N20,VIIRS,n,2.0NRT,300,3.2,N\n")


def test_parse_good_csv():
    assert len(parse_csv(GOOD)) == 1


def test_bad_key_text_is_an_error_not_empty_data():
    with pytest.raises(FirmsError):
        parse_csv("Invalid MAP_KEY.")


def test_missing_columns_is_an_error():
    with pytest.raises(FirmsError):
        parse_csv("latitude,longitude\n1,2\n")


def avail():
    return pd.DataFrame({"min_date": ["2012-01-19", "2025-06-01", "2018-01-01", "2025-06-01", "2023-01-01", "2025-06-01"],
                         "max_date": ["2025-05-31", "2026-12-07", "2025-05-31", "2026-12-07", "2025-05-31", "2026-12-07"]},
                        index=["VIIRS_SNPP_SP", "VIIRS_SNPP_NRT", "VIIRS_NOAA20_SP", "VIIRS_NOAA20_NRT",
                               "VIIRS_NOAA21_SP", "VIIRS_NOAA21_NRT"])


def covered_days(jobs):
    return {j[1] + pd.Timedelta(days=i).to_pytimedelta() for j in jobs for i in range(j[2])}


def test_plan_splits_at_sp_nrt_boundary_without_losing_days():
    jobs, unavailable = plan_requests(avail(), date(2025, 5, 26), date(2025, 6, 4))
    snpp = [j for j in jobs if j[0].startswith("VIIRS_SNPP")]
    assert {j[0] for j in snpp} == {"VIIRS_SNPP_SP", "VIIRS_SNPP_NRT"}
    assert len(covered_days(snpp)) == 10 and not [u for u in unavailable if u[0] == "VIIRS_SNPP"]
    sp_days = covered_days([j for j in snpp if j[0].endswith("_SP")])
    assert max(sp_days) == date(2025, 5, 31)


def test_plan_reports_days_no_product_covers():
    a = avail()
    a.loc["VIIRS_SNPP_NRT", "min_date"] = "2025-06-03"     # gap 6/1 and 6/2
    jobs, unavailable = plan_requests(a, date(2025, 5, 30), date(2025, 6, 4))
    gaps = [u for u in unavailable if u[0] == "VIIRS_SNPP"]
    assert sum(u[2] for u in gaps) == 2


def test_plan_chunks_never_exceed_five_days():
    jobs, _ = plan_requests(avail(), date(2025, 1, 1), date(2025, 1, 12))
    assert all(j[2] <= 5 for j in jobs)


def test_error_text_never_contains_the_key():
    from dfh.viirs import _scrub
    msg = "HTTPSConnectionPool: Max retries with url: /api/area/csv/SECRETKEY123/VIIRS_SNPP_SP/1,2,3,4/5/2025-01-01"
    assert "SECRETKEY123" not in _scrub(msg) and "csv/***/" in _scrub(msg)


def test_quota_error_is_waited_out_on_400_and_403(monkeypatch):
    import dfh.viirs as v

    class R:
        def __init__(self, code, text): self.status_code, self.text = code, text

    seq = [R(403, "Exceeding allowed transaction limit."), R(400, "Exceeding allowed transaction limit."), R(200, "latitude,x\n")]
    monkeypatch.setattr(v.requests, "get", lambda *a, **k: seq.pop(0))
    monkeypatch.setattr(v.time, "sleep", lambda s: None)
    assert v._get("https://x/api/area/csv/KEY/a").startswith("latitude")
