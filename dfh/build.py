"""Merge VIIRS and Sentinel-2 results into the public outputs.

Run:  python -m dfh.build            (needs both VIIRS and S2 outputs; stops otherwise)
      python -m dfh.build --s2-only  (explicit partial build: VIIRS shown as NOT RUN in the output)

Writes data/processed/sites_results.json and .csv and copies the JSON to docs/data/.
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import date

import numpy as np
import pandas as pd

from . import config as cfgmod
from .classify import classify_month, classify_scene, site_class

ROOT = cfgmod.ROOT
PROC = ROOT / "data" / "processed"
FIRMS_DOC = "https://firms.modaps.eosdis.nasa.gov/api/area/"
CLASSES = ["BURNING", "DARK_CANDIDATE", "PLUME_CANDIDATE", "NOT_ASSESSABLE", "NO_FLAG"]


def _clean(v):
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return None if np.isnan(v) else round(float(v), 4)
    return v


def main(s2_only: bool = False):
    cfg = cfgmod.load()
    year = cfg.study.year
    sites = pd.read_csv(ROOT / "data" / "sites.csv")
    s2 = pd.read_csv(PROC / "s2_scenes.csv", keep_default_na=False, na_values=[""])
    s2["month"] = s2["date"].str[:7]
    have_viirs = (PROC / "viirs_monthly.csv").exists()
    if not have_viirs and not s2_only:
        sys.exit("STOP: data/processed/viirs_monthly.csv is missing. Run `python -m dfh.viirs` first "
                 "(needs FIRMS_MAP_KEY). Use --s2-only for an explicit partial build.")
    vm = pd.read_csv(PROC / "viirs_monthly.csv") if have_viirs else None
    vs = json.loads((PROC / "viirs_summary.json").read_text()) if have_viirs else None
    s2meta = json.loads((PROC / "s2_meta.json").read_text())

    out_sites, flat = [], []
    for s in sites.itertuples(index=False):
        sid = s.site_id
        sc = s2[s2.site_id == sid].sort_values("date")
        vmon = vm[vm.site_id == sid].set_index("month") if have_viirs else None
        scenes, months, classes = [], [], []

        for r in sc.itertuples(index=False):
            if have_viirs and r.month in vmon.index:
                vr = vmon.loc[r.month]
                active, in_gap, nights = bool(vr.active), bool(vr.in_gap), int(vr.nights)
            else:
                active, in_gap, nights = False, False, None
            cls, basis = classify_scene(
                s2_assessable=bool(r.assessable), s2_hot=bool(getattr(r, "hot", False) is True),
                s2_plume=bool(getattr(r, "plume", False) is True), viirs_active=active,
                viirs_in_gap=in_gap, s2_reason=str(r.reason) if pd.notna(r.reason) else "")
            classes.append(cls)
            rec = {"record_type": "scene", "site_id": sid, "lat": s.lat, "lon": s.lon, "date": r.date,
                   "month": r.month, "class": cls, "basis": basis, "scene_id": r.scene_id,
                   "source_link": r.link, "tile": r.tile, "relative_orbit": _clean(r.relative_orbit),
                   "assessable": bool(r.assessable), "reason": r.reason if pd.notna(r.reason) else "",
                   "cloud_fraction": _clean(r.cloud_fraction), "water_fraction": _clean(r.water_fraction),
                   "mean_swir_b12": _clean(r.mean_swir_b12), "hot": _clean(getattr(r, "hot", None)),
                   "hot_z12": _clean(getattr(r, "hot_z12", None)), "hot_delta12": _clean(getattr(r, "hot_delta12", None)),
                   "hot_ratio_b12_b11": _clean(getattr(r, "hot_ratio_b12_b11", None)),
                   "plume": _clean(getattr(r, "plume", None)),
                   "plume_screen_run": _clean(getattr(r, "plume_screen_run", None)),
                   "plume_refs_agree": _clean(getattr(r, "plume_refs_agree", None)),
                   "plume_max_pixels": _clean(getattr(r, "plume_max_pixels", None)),
                   "viirs_nights_month": nights, "viirs_active_month": active if have_viirs else None,
                   "viirs_in_gap": in_gap if have_viirs else None}
            scenes.append(rec)

        if have_viirs:
            for m, vr in vmon.iterrows():
                if not m.startswith(str(year)):
                    continue
                cls, basis = classify_month(viirs_active=bool(vr.active), viirs_in_gap=bool(vr.in_gap),
                                            region_assessable=bool(vr.region_assessable))
                classes.append(cls)
                months.append({"month": m, "nights": int(vr.nights), "active": bool(vr.active),
                               "in_gap": bool(vr.in_gap), "region_assessable": bool(vr.region_assessable),
                               "class": cls})
                flat.append({"record_type": "viirs_month", "site_id": sid, "lat": s.lat, "lon": s.lon,
                             "date": f"{m}-01", "month": m, "class": cls, "basis": basis, "scene_id": "",
                             "source_link": FIRMS_DOC, "viirs_nights_month": int(vr.nights),
                             "viirs_active_month": bool(vr.active), "viirs_in_gap": bool(vr.in_gap)})
            timeline = [{"month": m, "nights": int(r.nights)} for m, r in vmon.iterrows()]
        else:
            timeline = []
        flat = flat + scenes if False else flat
        flat.extend(scenes)

        sclass = site_class(classes)
        vsum = vs["sites"][sid] if have_viirs else None
        tgt = sc
        out_sites.append({
            "site_id": sid, "lat": s.lat, "lon": s.lon, "group": s.group, "upstream_class": s.upstream_class,
            "site_class": sclass,
            "summary": {
                "s2_scenes": int(len(tgt)), "s2_assessable": int(tgt.assessable.sum()),
                "s2_hot_spot_scenes": int((tgt.get("hot") == True).sum()),  # noqa: E712
                "s2_plume_candidate_scenes": int((tgt.get("plume") == True).sum()),  # noqa: E712
                "s2_hot_scenes_in_viirs_gap": int(sum(1 for x in scenes if x.get("hot") is True and x.get("viirs_in_gap") is True)),
                "viirs": vsum, "eog_months_detected_2024": int(s.months_det_2024),
                "eog_months_detected_2025": int(s.months_det_2025)},
            "viirs_timeline": timeline, "viirs_months_year": months, "scenes": scenes})

    n_by = pd.Series([x["site_class"] for x in out_sites]).value_counts().to_dict()
    meta = {
        "title": "Dark Flare Hunt results (prototype)",
        "built": date.today().isoformat(), "year": year,
        "viirs_status": "run" if have_viirs else "NOT RUN (partial build, no FIRMS key)",
        "disclaimer": "Every class is a candidate for expert review. None is a finding about any company. "
                      "No operator names are attached.",
        "classes": CLASSES, "site_class_counts": n_by,
        "site_list_source": "EOG VIIRS Nightfire MYC25Q4, doi:10.5281/zenodo.23091822, CC BY-NC 4.0",
        "s2": s2meta, "viirs": (vs or {}).get("meta"),
        "config": {"viirs": vars(cfg.viirs), "s2": vars(cfg.s2), "study": vars(cfg.study)}}
    res = {"meta": meta, "sites": out_sites}
    PROC.mkdir(parents=True, exist_ok=True)
    (PROC / "sites_results.json").write_text(json.dumps(res, indent=1, default=_clean))
    pd.DataFrame(flat).to_csv(PROC / "sites_results.csv", index=False)
    (ROOT / "docs" / "data").mkdir(parents=True, exist_ok=True)
    for name in ("sites_results.json", "sites_results.csv", "viirs_monthly.csv", "s2_scenes.csv"):
        if (PROC / name).exists():
            shutil.copy(PROC / name, ROOT / "docs" / "data" / name)
    print("site classes:", n_by, "| rows:", len(flat), "| VIIRS:", meta["viirs_status"])


if __name__ == "__main__":
    main("--s2-only" in sys.argv)
