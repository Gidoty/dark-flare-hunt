"""How often does the Sentinel-2 hot-spot test agree with VIIRS night heat?

Run:  python -m dfh.validate
Reference = a VIIRS detection night within +/- viirs_match_days of the Sentinel-2 date at the site.
Only assessable Sentinel-2 scenes are compared. Numbers are reported as they come, with Wilson
95% intervals, because samples are small.
"""
from __future__ import annotations

import json
import math

import pandas as pd

from . import config as cfgmod

ROOT = cfgmod.ROOT
PROC = ROOT / "data" / "processed"


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def compare(s2: pd.DataFrame, nights: pd.DataFrame, days: int) -> pd.DataFrame:
    """Add viirs_near (bool) to assessable scenes: detection night within +/- days."""
    d = s2[s2["assessable"] == True].copy()  # noqa: E712
    d["dt"] = pd.to_datetime(d["date"])
    nn = nights.copy()
    nn["dt"] = pd.to_datetime(nn["acq_date"])
    by = {k: g["dt"].to_numpy() for k, g in nn.groupby("site_id")}
    near = []
    for r in d.itertuples():
        arr = by.get(r.site_id)
        near.append(bool(arr is not None and (abs((arr - r.dt.to_datetime64()) / pd.Timedelta(days=1)) <= days).any()))
    d["viirs_near"] = near
    d["hot"] = d["hot"].fillna(False).astype(bool)
    return d


def summarize(d: pd.DataFrame) -> dict:
    pos, neg = d[d.viirs_near], d[~d.viirs_near]
    tp, fn = int(pos.hot.sum()), int((~pos.hot).sum())
    fp, tn = int(neg.hot.sum()), int((~neg.hot).sum())
    n = tp + fn + fp + tn
    return {"assessable_scenes": n, "viirs_heat_and_s2_hot": tp, "viirs_heat_and_s2_not_hot": fn,
            "no_viirs_heat_and_s2_hot": fp, "no_viirs_heat_and_s2_not_hot": tn,
            "s2_hit_rate_when_viirs_heat": None if tp + fn == 0 else round(tp / (tp + fn), 3),
            "s2_hit_rate_ci95": wilson(tp, tp + fn),
            "s2_false_alarm_rate_when_no_viirs_heat": None if fp + tn == 0 else round(fp / (fp + tn), 3),
            "s2_false_alarm_ci95": wilson(fp, fp + tn),
            "overall_agreement": None if n == 0 else round((tp + tn) / n, 3)}


def main():
    cfg = cfgmod.load()
    if not (PROC / "viirs_site_nights.csv").exists():
        raise SystemExit("STOP: viirs_site_nights.csv missing; run `python -m dfh.viirs` first.")
    s2 = pd.read_csv(PROC / "s2_scenes.csv", keep_default_na=False, na_values=[""])
    sites = pd.read_csv(ROOT / "data" / "sites.csv")
    nights = pd.read_csv(PROC / "viirs_site_nights.csv")
    d = compare(s2, nights, cfg.s2.viirs_match_days).merge(sites[["site_id", "group"]], on="site_id")
    out = {"viirs_match_days": cfg.s2.viirs_match_days, "all_sites": summarize(d),
           "active_group": summarize(d[d.group == "active"]), "gap_group": summarize(d[d.group == "gap"]),
           "per_site": {sid: summarize(g) for sid, g in d.groupby("site_id")}}
    (PROC / "validation.json").write_text(json.dumps(out, indent=1))
    docs_data = PROC.parent.parent / "docs" / "data"
    docs_data.mkdir(parents=True, exist_ok=True)
    (docs_data / "validation.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ("all_sites", "active_group", "gap_group")}, indent=1))


if __name__ == "__main__":
    main()
