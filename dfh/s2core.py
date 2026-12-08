"""Sentinel-2 per-scene numerics: detectability, SWIR hot spot, MBMP-style methane screen.

Pure NumPy so every decision can be unit-tested. Inputs are small windows (default 3 km box,
20 m pixels) of surface reflectance (0..1) and the SCL scene-classification band, centred on a site.

The methane screen is a simplified screening inspired by the multi-band multi-pass (MBMP) idea of
Varon et al. (2021): it uses SWIR bands B11 and B12 and a non-plume reference observation of the
same site. It is NOT a reproduction of the published retrieval and gives no emission rate.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

PIXEL_M = 20.0
# Sentinel-2 L2A SCL classes
SCL_NODATA, SCL_SATURATED, SCL_SHADOW, SCL_WATER = 0, 1, 3, 6
SCL_CLOUD = (8, 9, 10)          # cloud medium/high probability, thin cirrus
SCL_BAD_FOR_SWIR = (0, 1, 3, 6, 8, 9, 10)
MAD_TO_SIGMA = 1.4826
SIGMA_FLOOR = 0.003             # reflectance; stops a perfectly flat background giving infinite z


def dist_grid(shape, centre_rc, res=PIXEL_M):
    """Distance in metres of every pixel centre from (row, col) centre (fractional allowed)."""
    rr, cc = np.indices(shape)
    return np.hypot(rr - centre_rc[0], cc - centre_rc[1]) * res


def robust_stats(x):
    x = x[np.isfinite(x)]
    if x.size < 20:
        return np.nan, np.nan
    med = np.median(x)
    return med, max(MAD_TO_SIGMA * np.median(np.abs(x - med)), SIGMA_FLOOR)


def detectability(scl, b12, dist, cfg):
    """Decide whether the scene can support a reliable check at this site.

    Returns metrics plus `assessable` and a `reason` ('' if assessable).
    Fractions are over pixels within bg_outer_m of the site.
    If b12 is None only the SCL-based checks run (cheap pre-screen before downloading SWIR);
    `assessable` is then provisional and the low-reflectance check is skipped.
    """
    roi = dist <= cfg.bg_outer_m
    n = max(int(roi.sum()), 1)
    cloud = np.isin(scl, SCL_CLOUD + (SCL_SHADOW,)) & roi
    water = (scl == SCL_WATER) & roi
    nodata = np.isin(scl, (SCL_NODATA, SCL_SATURATED)) & roi
    site = dist <= cfg.site_radius_m
    site_valid = ~np.isin(scl, SCL_BAD_FOR_SWIR)
    bg = (dist >= cfg.bg_inner_m) & roi & ~np.isin(scl, SCL_BAD_FOR_SWIR)
    mean_b12 = float(np.nanmean(b12[bg])) if (b12 is not None and bg.sum() >= 20) else float("nan")
    m = {
        "cloud_fraction": round(float(cloud.sum() / n), 4),
        "water_fraction": round(float(water.sum() / n), 4),
        "nodata_fraction": round(float(nodata.sum() / n), 4),
        "site_valid_fraction": round(float((site_valid & site).sum() / max(site.sum(), 1)), 4),
        "mean_swir_b12": None if np.isnan(mean_b12) else round(mean_b12, 4),
    }
    reason = ""
    if m["nodata_fraction"] > cfg.max_cloud_fraction:
        reason = "no_data_or_saturated"
    elif m["cloud_fraction"] > cfg.max_cloud_fraction:
        reason = "cloud"
    elif m["water_fraction"] > cfg.max_water_fraction:
        reason = "water"
    elif m["site_valid_fraction"] < cfg.min_site_valid:
        reason = "site_obscured"
    elif b12 is not None and (np.isnan(mean_b12) or mean_b12 < cfg.min_swir_reflectance):
        reason = "low_swir_reflectance"
    m["assessable"] = reason == ""
    m["reason"] = reason
    return m


def hotspot(b11, b12, scl, dist, cfg):
    """SWIR hot spot: strongest B12 pixel at the site vs local background.

    Flame emission raises B12 sharply and, unlike natural surfaces, makes B12/B11 exceed 1.
    Strong flames saturate both SWIR bands (apparent reflectance ~1.5), which drives B12/B11 back
    to ~1; natural land never reaches SWIR reflectance near 1, so B12 >= hot_saturation_b12 also
    counts. Needs z-score and absolute excess, plus (B12/B11 >= hot_ratio OR saturated B12).
    (The saturation branch was added after inspecting one active site during development.)
    """
    valid = ~np.isin(scl, SCL_BAD_FOR_SWIR)
    site = (dist <= cfg.site_radius_m) & valid
    bg = (dist >= cfg.bg_inner_m) & (dist <= cfg.bg_outer_m) & valid
    med, sig = robust_stats(b12[bg])
    if not site.any() or np.isnan(med):
        return {"hot": False, "b12_site_max": None, "b12_bg_median": None, "z12": None,
                "delta12": None, "ratio_b12_b11": None, "hot_dist_m": None}
    idx = np.argmax(np.where(site, b12, -np.inf))
    r, c = np.unravel_index(idx, b12.shape)
    peak = float(b12[r, c])
    z = (peak - med) / sig
    delta = peak - med
    ratio = float(b12[r, c] / b11[r, c]) if b11[r, c] > 0 else float("inf")
    flame_like = ratio >= cfg.hot_ratio or peak >= cfg.hot_saturation_b12
    hot = bool(z >= cfg.hot_z and delta >= cfg.hot_min_delta and flame_like)
    return {"hot": hot, "b12_site_max": round(peak, 4), "b12_bg_median": round(float(med), 4),
            "z12": round(float(z), 2), "delta12": round(float(delta), 4),
            "ratio_b12_b11": round(ratio, 3), "hot_dist_m": round(float(dist[r, c]), 0)}


def methane_screen(b11_t, b12_t, b11_r, b12_r, scl_t, scl_r, dist, cfg):
    """MBMP-style screen of one target scene against one reference scene.

    1. Per band, scale the target to the reference with a robust median ratio over background
       pixels (removes overall illumination / aerosol differences), then take the fractional
       change dR_b = (c_b * R_t,b - R_r,b) / R_r,b.
    2. Remove the part of the B12 change that tracks B11 (surface changes hit both bands; the
       stronger methane absorption in B12 does not): s = dR12 - k * dR11, k fitted on background.
    3. Flag a plume if >= plume_min_pixels connected pixels have s below -max(plume_z * sigma,
       plume_min_delta) AND a B11 change no larger than plume_max_b11_ratio x the B12 change.
       Changes larger than plume_max_delta are treated as surface change, and scenes whose
       threshold exceeds plume_max_delta are reported as insensitive (no power), not "no plume".
       (Both limits were added after the first pass produced only implausible 33-120% "plumes".)
       Negative = extra absorption in B12.
    """
    bad_t, bad_r = np.isin(scl_t, SCL_BAD_FOR_SWIR), np.isin(scl_r, SCL_BAD_FOR_SWIR)
    roi = dist <= cfg.bg_outer_m
    ok = roi & ~bad_t & ~bad_r & (b12_r >= 0.03) & (b11_r >= 0.03) & (b12_t > 0) & (b11_t > 0)
    bg = ok & (dist >= cfg.bg_inner_m)
    out = {"plume": False, "n_pixels": 0, "min_signal": None, "sigma": None, "k": None, "sensitive": None}
    if bg.sum() < 200:
        out["note"] = "too_few_background_pixels"
        return out
    c11 = np.median(b11_r[bg] / b11_t[bg])
    c12 = np.median(b12_r[bg] / b12_t[bg])
    d11 = (c11 * b11_t - b11_r) / b11_r
    d12 = (c12 * b12_t - b12_r) / b12_r
    x, y = d11[bg], d12[bg]
    vx = np.var(x)
    k = float(np.clip(np.cov(x, y)[0, 1] / vx, 0.0, 1.5)) if vx > 0 else 0.0
    s = d12 - k * d11
    _, sig = robust_stats(s[bg])
    thr = -max(cfg.plume_z * sig, cfg.plume_min_delta)
    out["sensitive"] = bool(-thr <= cfg.plume_max_delta)
    if not out["sensitive"]:
        # Background noise is so high that the detection threshold exceeds any plausible methane
        # signal: the screen has no power on this scene. Say so; do not report "no plume".
        out.update({"sigma": round(float(sig), 4), "k": round(k, 3), "threshold": round(float(thr), 4),
                    "note": "insensitive_noisy_background"})
        return out
    # B11 absorbs CH4 much more weakly than B12, so a real plume pixel shows a B11 drop clearly
    # smaller than its B12 drop. A drop of similar size in both bands is a surface change.
    # Drops larger than plume_max_delta are surface change (new bare ground, shadow, water), not gas.
    cand = ok & (s <= thr) & (s >= -cfg.plume_max_delta) & (d11 >= cfg.plume_max_b11_ratio * d12)
    lab, n = ndimage.label(cand)
    biggest = int(np.bincount(lab.ravel())[1:].max()) if n else 0
    out.update({"plume": bool(biggest >= cfg.plume_min_pixels), "n_pixels": biggest,
                "min_signal": round(float(np.min(s[ok])), 4), "sigma": round(float(sig), 4),
                "k": round(k, 3), "threshold": round(float(thr), 4)})
    return out
