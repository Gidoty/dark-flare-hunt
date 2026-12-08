"""Run the Sentinel-2 checks for every site in data/sites.csv over the study year.

Run:  python -m dfh.s2run
Output: data/processed/s2_scenes.csv  (one row per site x scene; every scene is listed,
including the NOT_ASSESSABLE ones, with the reason).
Any read failure is recorded in the `read_error` column and counted; scenes are never dropped
silently and nothing is substituted.
"""
from __future__ import annotations

import json
import sys
from datetime import date

import numpy as np
import pandas as pd

from . import config as cfgmod
from . import s2io
from .s2core import detectability, dist_grid, hotspot, methane_screen

ROOT = cfgmod.ROOT


def process_site(cat, site, cfg):
    s2c, year = cfg.s2, cfg.study.year
    items = s2io.search_scenes(cat, site.lat, site.lon, f"{year - s2c.ref_lookback_years}-01-01", f"{year}-12-31")
    half = s2c.window_px
    shape = (2 * half + 1,) * 2

    # Pass 1: SCL for every scene (cheap), reject cloudy/water/no-data scenes before SWIR download.
    scl_res = s2io.parallel(lambda it: s2io.read_window(it, site.lat, site.lon, half, bands=("SCL",)), items)
    rows, keep = [], []
    for it, res in zip(items, scl_res):
        row = {"site_id": site.site_id, **s2io.scene_meta(it)}
        row["role"] = "target" if it.datetime.year == year else "reference_only"
        if isinstance(res, Exception):
            row.update(read_error=repr(res)[:200], assessable=False, reason="read_error")
            rows.append(row)
            continue
        dist = dist_grid(shape, res["centre"])
        row.update(detectability(res["SCL"], None, dist, s2c))
        row["read_error"] = ""
        rows.append(row)
        if row["assessable"]:
            keep.append((len(rows) - 1, it, res["SCL"], dist))

    # Pass 2: SWIR bands for provisionally assessable scenes.
    swir = s2io.parallel(lambda k: s2io.read_window(k[1], site.lat, site.lon, half, bands=("B11", "B12")), keep)
    store = {}
    for (ri, it, scl, dist), res in zip(keep, swir):
        row = rows[ri]
        if isinstance(res, Exception):
            row.update(read_error=repr(res)[:200], assessable=False, reason="read_error")
            continue
        det = detectability(scl, res["B12"], dist, s2c)
        row.update(det)
        if not det["assessable"]:
            continue
        row.update({f"hot_{k}" if k != "hot" else "hot": v for k, v in hotspot(res["B11"], res["B12"], scl, dist, s2c).items()})
        store[ri] = (res["B11"], res["B12"], scl, dist)

    # Methane screen against clean references of the SAME relative orbit (same geometry).
    for ri, (b11, b12, scl, dist) in store.items():
        row = rows[ri]
        if row["role"] != "target":
            continue
        cands = [r for r in store if r != ri and rows[r]["relative_orbit"] == row["relative_orbit"]
                 and rows[r]["tile"] == row["tile"] and not rows[r].get("hot")]
        cands.sort(key=lambda r: (rows[r]["cloud_fraction"], -(rows[r]["mean_swir_b12"] or 0)))
        refs = cands[: s2c.n_references]
        if len(refs) < min(2, s2c.n_references):
            row.update(plume_screen_run=False, plume=False, plume_refs_used=len(refs), plume_refs_agree=0)
            continue
        row["plume_ref_ids"] = ";".join(rows[r]["scene_id"] for r in refs)
        results = [methane_screen(b11, b12, store[r][0], store[r][1], scl, store[r][2], dist, s2c) for r in refs]
        results_ok = [r for r in results if r.get("sensitive")]
        if not results_ok:
            row.update(plume_screen_run=False, plume=False, plume_refs_used=len(refs), plume_refs_agree=0,
                       plume_note="insensitive_noisy_background")
            continue
        results = results_ok
        agree = sum(r["plume"] for r in results)
        best = max(results, key=lambda r: r["n_pixels"])
        row.update(plume_screen_run=True, plume=bool(agree >= min(s2c.ref_agree, len(results))),
                   plume_refs_used=len(refs), plume_refs_agree=int(agree),
                   plume_max_pixels=best["n_pixels"], plume_min_signal=best["min_signal"],
                   plume_sigma=best["sigma"])
    return rows


def main():
    cfg = cfgmod.load()
    sites = pd.read_csv(ROOT / "data" / "sites.csv")
    cat = s2io.open_catalog()
    all_rows = []
    for site in sites.itertuples(index=False):
        rows = process_site(cat, site, cfg)
        rows = [r for r in rows if r["role"] == "target"]
        df = pd.DataFrame(rows)
        n_ok = int(df["assessable"].sum()) if len(df) else 0
        n_err = int((df.get("read_error", "") != "").sum()) if len(df) else 0
        print(f"{site.site_id}: {len(df)} scenes, {n_ok} assessable, {n_err} read errors", flush=True)
        all_rows += rows
    df = pd.DataFrame(all_rows)
    out = ROOT / "data" / "processed"
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "s2_scenes.csv", index=False)
    meta = {"accessed": date.today().isoformat(), "year": cfg.study.year, "n_rows": len(df),
            "n_read_errors": int((df["read_error"] != "").sum()), "config": {"s2": vars(cfg.s2)}}
    (out / "s2_meta.json").write_text(json.dumps(meta, indent=1))
    if meta["n_read_errors"]:
        print(f"WARNING: {meta['n_read_errors']} scene reads failed; see read_error column. "
              f"Those scenes are labelled NOT_ASSESSABLE (read_error), not guessed.")


if __name__ == "__main__":
    main()
