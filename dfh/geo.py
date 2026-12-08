"""Distance and detection-to-site matching."""
from __future__ import annotations

import numpy as np
import pandas as pd

EARTH_R = 6371008.8


def haversine_m(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_R * np.arcsin(np.sqrt(a))


def match_detections(sites: pd.DataFrame, dets: pd.DataFrame, radius_m: float) -> pd.DataFrame:
    """Return one row per (site, detection) pair within radius_m.

    sites: columns site_id, lat, lon.  dets: columns latitude, longitude, acq_date (+ anything else).
    A detection within radius of several sites is matched to each of them (sites are far apart
    relative to the radius in practice; overlaps are reported by the caller, not hidden).
    """
    if dets.empty or sites.empty:
        return pd.DataFrame(columns=["site_id", "dist_m", *dets.columns])
    dl, dn = dets["latitude"].to_numpy(), dets["longitude"].to_numpy()
    out = []
    for s in sites.itertuples(index=False):
        d = haversine_m(s.lat, s.lon, dl, dn)
        m = d <= radius_m
        if m.any():
            part = dets.loc[m].copy()
            part.insert(0, "dist_m", d[m])
            part.insert(0, "site_id", s.site_id)
            out.append(part)
    if not out:
        return pd.DataFrame(columns=["site_id", "dist_m", *dets.columns])
    return pd.concat(out, ignore_index=True)
