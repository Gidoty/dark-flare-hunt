"""NASA FIRMS VIIRS 375 m active fire: fetch, match to sites, monthly persistence timeline.

Run:  python -m dfh.viirs
Needs a free FIRMS MAP_KEY in the environment or a gitignored .env file (FIRMS_MAP_KEY=...).
If the key is missing or any request fails, this stops with an error. It never fills gaps.
"""
from __future__ import annotations

import io
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

from . import config as cfgmod
from .geo import match_detections
from .persistence import (month_index, monthly_nights, region_assessable, site_timeline, summarize_gap)

API = "https://firms.modaps.eosdis.nasa.gov/api"
SENSORS = ["VIIRS_SNPP", "VIIRS_NOAA20", "VIIRS_NOAA21"]
ROOT = cfgmod.ROOT
CACHE = ROOT / "data" / "raw" / "firms"
REQUIRED_COLS = {"latitude", "longitude", "acq_date", "acq_time", "daynight"}


class FirmsError(RuntimeError):
    pass


def get_key() -> str:
    key = os.environ.get("FIRMS_MAP_KEY", "").strip()
    if not key:
        try:
            from dotenv import dotenv_values
            key = (dotenv_values(ROOT / ".env").get("FIRMS_MAP_KEY") or "").strip()
        except ImportError:
            pass
    if not key:
        raise FirmsError("FIRMS_MAP_KEY not found. Put it in a gitignored .env file "
                         "(see .env.example) or set it as an environment variable. "
                         "Free key: https://firms.modaps.eosdis.nasa.gov/api/map_key/")
    return key


def parse_csv(text: str) -> pd.DataFrame:
    """Parse a FIRMS CSV body. Anything that is not a CSV with the expected columns is an error
    (FIRMS reports bad keys and quota problems as plain text)."""
    head = text.lstrip()[:200]
    if not head.startswith("latitude"):
        raise FirmsError(f"unexpected FIRMS response: {head[:150]!r}")
    df = pd.read_csv(io.StringIO(text))
    missing = REQUIRED_COLS - set(df.columns)
    if missing:
        raise FirmsError(f"FIRMS CSV lacks columns {sorted(missing)}")
    return df


def _scrub(text: str) -> str:
    """Remove the MAP_KEY (a path segment after /csv/) from anything that may be printed."""
    import re
    return re.sub(r"(/api/(?:area|data_availability)/csv/)[^/\s'\"]+", r"\1***", text)


def _get(url: str, tries: int = 5) -> str:
    """GET with retries. A FIRMS quota error (5000 transactions per 10 minutes) is waited out for
    up to ~20 minutes; any other persistent failure raises, so gaps are never silently skipped."""
    last, quota_waits = None, 0
    i = 0
    while i < tries:
        try:
            r = requests.get(url, timeout=120)
            if r.status_code == 200:
                return r.text
            last = f"HTTP {r.status_code}: {r.text[:120]!r}"
            if r.status_code in (400, 403, 429) and "transaction limit" in r.text.lower() and quota_waits < 30:
                quota_waits += 1
                time.sleep(60)
                continue            # quota wait does not use up a normal retry
            if r.status_code in (400, 401, 403):
                break  # not retryable
        except requests.RequestException as e:
            last = repr(e)
        time.sleep(2 ** i)
        i += 1
    raise FirmsError(f"FIRMS request failed after retries ({_scrub(str(last))})")


def availability(key: str) -> pd.DataFrame:
    """Per product min/max date available (data_id, min_date, max_date)."""
    text = _get(f"{API}/data_availability/csv/{key}/ALL")
    df = pd.read_csv(io.StringIO(text))
    if "data_id" not in df.columns:
        raise FirmsError(f"unexpected availability response: {text[:150]!r}")
    return df.set_index("data_id")


def plan_requests(avail: pd.DataFrame, start: date, end: date):
    """(product, run_start, days) for every run of <= 5 days that one product can serve.

    The product is chosen per day: standard processing (SP) where available, else near real time
    (NRT). Runs never straddle a product boundary. Days no product covers are returned in
    `unavailable` as (sensor, run_start, days) so gaps are reported, never hidden.
    """
    jobs, unavailable = [], []
    for sensor in SENSORS:
        ranges = {}
        for p in (f"{sensor}_SP", f"{sensor}_NRT"):
            if p in avail.index:
                ranges[p] = (pd.to_datetime(avail.loc[p, "min_date"]).date(),
                             pd.to_datetime(avail.loc[p, "max_date"]).date())
        run_prod, run_start, run_len = "unset", None, 0

        def flush():
            if run_len:
                (jobs if run_prod else unavailable).append(
                    (run_prod, run_start, run_len) if run_prod else (sensor, run_start, run_len))

        d = start
        while d <= end:
            pick = next((p for p in (f"{sensor}_SP", f"{sensor}_NRT")
                         if p in ranges and ranges[p][0] <= d <= ranges[p][1]), None)
            if pick != run_prod or run_len == 5:
                flush()
                run_prod, run_start, run_len = pick, d, 0
            run_len += 1
            d += timedelta(days=1)
        flush()
    return jobs, unavailable


def fetch_chunk(key, bbox_swne, product, d, days) -> pd.DataFrame:
    south, west, north, east = bbox_swne
    f = CACHE / f"{product}_{d.isoformat()}_{days}.csv"
    if f.exists():
        return parse_csv(f.read_text())
    url = f"{API}/area/csv/{key}/{product}/{west},{south},{east},{north}/{days}/{d.isoformat()}"
    text = _get(url)
    df = parse_csv(text)
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    df["product"] = product
    return df


def fetch_all(key, bbox_swne, start: date, end: date, workers: int = 2):
    avail = availability(key)
    jobs, unavailable = plan_requests(avail, start, end)
    if not jobs:
        raise FirmsError("FIRMS reports no data for the requested period")
    with ThreadPoolExecutor(workers) as ex:
        parts = list(ex.map(lambda j: fetch_chunk(key, bbox_swne, *j), jobs))
    parts = [p.assign(product=j[0]) for p, j in zip(parts, jobs)]
    empty = [j for p_, j in zip(parts, jobs) if p_.empty]       # header-only chunks: real no-data periods
    dets = pd.concat([p_ for p_ in parts if not p_.empty], ignore_index=True)
    for c in ("latitude", "longitude"):
        dets[c] = pd.to_numeric(dets[c], errors="raise")        # malformed values raise, never dropped
    dets.attrs["empty_chunks"] = [(j[0], j[1].isoformat(), j[2]) for j in empty]
    dets["sensor"] = dets["product"].str.replace(r"_(SP|NRT)$", "", regex=True)
    return dets, unavailable, avail


def coverage_report(dets: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Detections per sensor-month in the whole bounding box (all VIIRS, night)."""
    n = dets[dets["daynight"] == "N"].copy()
    n["month"] = pd.to_datetime(n["acq_date"]).dt.to_period("M")
    tab = n.groupby(["month", "sensor"]).size().unstack(fill_value=0)
    return tab.reindex(month_index(start.isoformat()[:7], end.isoformat()[:7]), fill_value=0)


def main():
    cfg = cfgmod.load()
    key = get_key()
    year = cfg.study.year
    start, end = date.fromisoformat(cfg.study.baseline_start), date(year, 12, 31)
    sites = pd.read_csv(ROOT / "data" / "sites.csv")
    ctrl = pd.read_csv(ROOT / "data" / "control_sites.csv")
    dets, unavailable, avail = fetch_all(key, cfg.study.bbox, start, end)
    cov = coverage_report(dets, start, end)
    if dets.attrs.get("empty_chunks"):
        print("NOTE: FIRMS returned no rows at all for these chunks (kept as no-data, not zero-heat):",
              dets.attrs["empty_chunks"])
    if unavailable:
        by = pd.DataFrame(unavailable, columns=["sensor", "start", "days"]).groupby("sensor").agg(
            first=("start", "min"), last=("start", "max"), chunks=("days", "size"))
        print("NOTE: some sensor periods are not available in FIRMS and were skipped:\n", by)
    print("Night detections per month and sensor (whole bounding box):\n", cov.tail(14))
    yr_months = [m for m in cov.index if m.year == year]
    empty = [str(m) for m in yr_months if cov.loc[m].sum() == 0]
    if empty:
        sys.exit(f"STOP: no VIIRS detections at all in bbox for months {empty}; {year} coverage is "
                 f"unusable. Re-run with study.year = {year - 1} in config.toml if intended.")

    night = dets[dets["daynight"] == "N"]
    all_sites = pd.concat([sites[["site_id", "lat", "lon"]], ctrl[["site_id", "lat", "lon"]]]).drop_duplicates("site_id")
    matched = match_detections(all_sites, night, cfg.viirs.match_radius_m)
    months = month_index(cfg.study.baseline_start[:7], f"{year}-12")
    nights = monthly_nights(matched, all_sites.site_id, months)
    ctrl_ids = [c for c in ctrl.site_id if c not in set(sites.site_id)]
    v = cfg.viirs
    assess = region_assessable(nights[ctrl_ids], v.active_min_nights, v.region_min_share)

    rows, summaries = [], {}
    for sid in sites.site_id:
        tl = site_timeline(nights[sid], assess, active_min_nights=v.active_min_nights,
                           window=v.persist_window_months, min_active=v.persist_min_active, gap_min=v.gap_min_months)
        tl.insert(0, "site_id", sid)
        tl.index.name = "month"
        rows.append(tl.reset_index().assign(month=lambda x: x["month"].astype(str)))
        summaries[sid] = summarize_gap(tl) | {
            "active_months_year": int(tl[tl.index.year == year]["active"].sum()),
            "nights_year": int(tl[tl.index.year == year]["nights"].sum())}
    out = ROOT / "data" / "processed"
    out.mkdir(parents=True, exist_ok=True)
    # one row per site and detection night (used for the S2 vs VIIRS validation)
    m = matched[matched.site_id.isin(sites.site_id)]
    nn = (m.groupby(["site_id", "acq_date"]).agg(sensors=("sensor", lambda x: ";".join(sorted(set(x)))),
                                                n_detections=("sensor", "size")).reset_index())
    nn.to_csv(out / "viirs_site_nights.csv", index=False)
    pd.concat(rows).to_csv(out / "viirs_monthly.csv", index=False)
    meta = {"accessed": date.today().isoformat(), "year": year, "n_control_sites": len(ctrl_ids),
            "products_used": sorted(dets["product"].unique().tolist()),
            "availability": {k: [str(r.min_date), str(r.max_date)] for k, r in avail.iterrows() if k.startswith("VIIRS")},
            "empty_firms_chunks": dets.attrs.get("empty_chunks", []),
            "regional_assessable_months": {str(m): bool(b) for m, b in assess.items()},
            "config": {"viirs": vars(v)}}
    (out / "viirs_summary.json").write_text(json.dumps({"meta": meta, "sites": summaries}, indent=1))
    cov.to_csv(out / "viirs_coverage_bbox.csv")
    print(json.dumps(summaries, indent=1))


if __name__ == "__main__":
    try:
        main()
    except FirmsError as e:
        sys.exit(f"STOP (FIRMS): {e}")
