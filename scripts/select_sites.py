"""Build data/sites.csv: 10-20 onshore Niger Delta flare sites from the open EOG VIIRS Nightfire
MYC25Q4 catalogue (Zenodo, CC BY-NC 4.0). Selection rules are fixed in code and documented in the
README; nothing is hand-picked.

Groups
  active    top-N persistent-in-2025 sites by 2025 flared volume (for validation)
  gap       persistent in >=2 of 2021-2023 but detected in <=4 months of 2025 (dark-candidate test)
Onshore check: a site is onshore if Sentinel-2 SCL shows land (not water) at the site in the
clearest scenes. The catalogue has no onshore/offshore flag.
"""
from __future__ import annotations

import hashlib
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dfh import s2io  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
ZEN = "https://zenodo.org/api/records/23091822/files"
N_ACTIVE = 12
POOL_MIN_LAT = 4.0


def fetch(name):
    p = RAW / name
    if not p.exists():
        r = requests.get(f"{ZEN}/{name}/content", timeout=300)
        r.raise_for_status()
        p.write_bytes(r.content)
    return p


def verified_sites_file():
    sums = {l.split()[1]: l.split()[0] for l in fetch("CHECKSUMS.sha256").read_text().splitlines() if l.strip()}
    p = fetch("annual_flare_site_records.csv")
    got = hashlib.sha256(p.read_bytes()).hexdigest()
    if got != sums["annual_flare_site_records.csv"]:
        sys.exit("CHECKSUM MISMATCH for annual_flare_site_records.csv: refusing to use it")
    return p


def onshore_check(cat, lat, lon, n_scenes=6):
    """Median water share at the site and in a 41x41 px window across the clearest 2024-2025 scenes."""
    items = s2io.search_scenes(cat, lat, lon, "2024-01-01", "2025-12-31")
    items = sorted(items, key=lambda i: i.properties.get("eo:cloud_cover", 100))[:n_scenes]
    site_w, win_w = [], []
    for it in items:
        try:
            a = s2io.read_window(it, lat, lon, 20, bands=("SCL",))["SCL"]
        except Exception as e:  # noqa: BLE001
            print("  read failed", it.id, e)
            continue
        valid = a != 0
        if valid.sum() == 0:
            continue
        site_w.append(float((a[18:23, 18:23] == 6).mean()))
        win_w.append(float(((a == 6) & valid).sum() / valid.sum()))
    if not site_w:
        return None, None, 0
    return float(np.median(site_w)), float(np.median(win_w)), len(site_w)


def main():
    d = pd.read_csv(verified_sites_file())
    n = d[(d.country_iso == "NGA") & (d.lat > POOL_MIN_LAT)].copy()
    pv = lambda col: n.pivot(index="flare_id", columns="year", values=col)  # noqa: E731
    reg, md, bcm = pv("regime"), pv("months_detected"), pv("bcm")
    loc = n.drop_duplicates("flare_id").set_index("flare_id")[["lat", "lon", "upstream_class"]]
    tab = loc.join(reg[[2021, 2022, 2023, 2024, 2025]].add_prefix("regime_")) \
             .join(md[[2021, 2022, 2023, 2024, 2025]].add_prefix("months_det_")) \
             .join(bcm[[2023, 2024, 2025]].add_prefix("bcm_"))
    pers_before = (reg[[2021, 2022, 2023]] == "persistent").sum(axis=1)
    gap_mask = (pers_before >= 2) & (md[2025] <= 4)
    act_mask = reg[2025] == "persistent"
    cat = s2io.open_catalog()

    # Control sites for VIIRS regional detectability: every persistent-in-2024 Nigerian site.
    ctrl = tab[reg[2024] == "persistent"].reset_index().rename(columns={"flare_id": "site_id"})
    ctrl[["site_id", "lat", "lon"]].to_csv(ROOT / "data" / "control_sites.csv", index=False)

    chosen = []
    for group, mask, rank_col, limit in (("gap", gap_mask, "bcm_2023", None),
                                         ("active", act_mask, "bcm_2025", N_ACTIVE)):
        cand = tab[mask].sort_values(rank_col, ascending=False)
        got = 0
        for sid, row in cand.iterrows():
            if limit and got >= limit:
                break
            sw, ww, k = onshore_check(cat, row.lat, row.lon)
            on = sw is not None and sw < 0.3 and ww < 0.5
            print(f"{group:6s} {sid:9s} {row.lat:.4f},{row.lon:.4f} site_water={sw} win_water={ww} n={k} -> "
                  f"{'ONSHORE' if on else 'rejected'}")
            if on:
                chosen.append(dict(site_id=sid, group=group, site_water=round(sw, 3), win_water=round(ww, 3),
                                   **row.to_dict()))
                got += 1
    out = pd.DataFrame(chosen)
    out["catalogue"] = "EOG VIIRS Nightfire MYC25Q4 (doi:10.5281/zenodo.23091822)"
    out.to_csv(ROOT / "data" / "sites.csv", index=False)
    print(out[["site_id", "group", "lat", "lon", "months_det_2024", "months_det_2025"]].to_string())
    print(f"\n{len(out)} sites written; accessed {date.today()}")


if __name__ == "__main__":
    main()
