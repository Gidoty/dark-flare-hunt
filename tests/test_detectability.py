"""Logic tests on synthetic arrays. These test the code paths only; no synthetic value is ever
written to a results file or presented as an observation."""
import numpy as np
import pytest

from dfh.config import load
from dfh.s2core import detectability, dist_grid, hotspot, methane_screen

CFG = load().s2
N = 151
C = (75, 75)


def scene(b12_level=0.15, scl_val=4, seed=0):
    rng = np.random.default_rng(seed)
    b12 = b12_level + rng.normal(0, 0.004, (N, N))
    b11 = 1.6 * b12 + rng.normal(0, 0.005, (N, N))   # vegetation-like: B11 > B12
    scl = np.full((N, N), scl_val, dtype=np.uint8)
    return b11, b12, scl, dist_grid((N, N), C)


def test_clear_scene_is_assessable():
    _, b12, scl, d = scene()
    m = detectability(scl, b12, d, CFG)
    assert m["assessable"] and m["reason"] == ""


def test_cloud_blocks_assessment():
    _, b12, scl, d = scene()
    scl[:, :80] = 9
    m = detectability(scl, b12, d, CFG)
    assert not m["assessable"] and m["reason"] == "cloud"


def test_water_blocks_assessment():
    _, b12, scl, d = scene()
    scl[:] = 6
    assert detectability(scl, b12, d, CFG)["reason"] == "water"


def test_low_swir_reflectance_blocks_assessment():
    _, b12, scl, d = scene(b12_level=0.02)
    assert detectability(scl, b12, d, CFG)["reason"] == "low_swir_reflectance"


def test_cloud_over_site_blocks_even_if_window_mostly_clear():
    _, b12, scl, d = scene()
    scl[70:80, 70:80] = 8     # 200 m x 200 m over the site
    assert detectability(scl, b12, d, CFG)["reason"] == "site_obscured"


def test_flame_pixel_is_hot():
    b11, b12, scl, d = scene()
    b12[75, 75], b11[75, 75] = 0.60, 0.45          # B12/B11 > 1, strong excess
    h = hotspot(b11, b12, scl, d, CFG)
    assert h["hot"] and h["ratio_b12_b11"] > 1


def test_bright_bare_soil_pad_is_not_hot():
    b11, b12, scl, d = scene()
    b12[73:78, 73:78], b11[73:78, 73:78] = 0.40, 0.55   # bright but B12/B11 < 1 (soil-like)
    assert not hotspot(b11, b12, scl, d, CFG)["hot"]


def test_flat_site_is_not_hot():
    b11, b12, scl, d = scene()
    assert not hotspot(b11, b12, scl, d, CFG)["hot"]


def _pair(seed=1):
    b11, b12, scl, d = scene(seed=seed)
    rng = np.random.default_rng(seed + 10)
    return (b11.copy(), b12.copy(), b11 * (1 + rng.normal(0, 0.002, b11.shape)),
            b12 * (1 + rng.normal(0, 0.002, b12.shape)), scl, d)


def test_methane_absorption_patch_flags_plume():
    b11t, b12t, b11r, b12r, scl, d = _pair()
    b12t[70:85, 75:95] *= 0.93                      # 7% extra B12 absorption over ~300 px
    r = methane_screen(b11t, b12t, b11r, b12r, scl, scl, d, CFG)
    assert r["plume"] and r["n_pixels"] >= CFG.plume_min_pixels


def test_uniform_illumination_change_is_not_plume():
    b11t, b12t, b11r, b12r, scl, d = _pair()
    b11t, b12t = b11t * 0.9, b12t * 0.9             # whole scene darker
    assert not methane_screen(b11t, b12t, b11r, b12r, scl, scl, d, CFG)["plume"]


def test_surface_change_affecting_both_bands_is_not_plume():
    b11t, b12t, b11r, b12r, scl, d = _pair()
    b11t[70:85, 75:95] *= 0.93
    b12t[70:85, 75:95] *= 0.93                      # same drop in both bands = surface, not CH4
    assert not methane_screen(b11t, b12t, b11r, b12r, scl, scl, d, CFG)["plume"]


def test_tiny_patch_below_min_pixels_is_not_plume():
    b11t, b12t, b11r, b12r, scl, d = _pair()
    b12t[75:77, 75:77] *= 0.85                      # 4 pixels
    assert not methane_screen(b11t, b12t, b11r, b12r, scl, scl, d, CFG)["plume"]


def test_scl_only_prescreen_rejects_cloud_without_swir():
    _, _, scl, d = scene()
    scl[:, :80] = 9
    assert detectability(scl, None, d, CFG)["reason"] == "cloud"


def test_scl_only_prescreen_passes_clear_scene_provisionally():
    _, _, scl, d = scene()
    m = detectability(scl, None, d, CFG)
    assert m["assessable"] and m["mean_swir_b12"] is None


def test_saturated_flame_with_ratio_near_one_is_hot():
    b11, b12, scl, d = scene()
    b12[75, 75], b11[75, 75] = 1.55, 1.56           # both bands saturated: ratio ~ 0.99
    h = hotspot(b11, b12, scl, d, CFG)
    assert h["ratio_b12_b11"] < 1.0 and h["hot"]


def test_bright_unsaturated_pad_with_ratio_below_one_stays_not_hot():
    b11, b12, scl, d = scene()
    b12[75, 75], b11[75, 75] = 0.60, 0.65
    assert not hotspot(b11, b12, scl, d, CFG)["hot"]


def test_implausibly_large_drop_is_surface_change_not_plume():
    b11t, b12t, b11r, b12r, scl, d = _pair()
    b12t[70:85, 75:95] *= 0.30                      # 70% drop: not physically methane
    assert not methane_screen(b11t, b12t, b11r, b12r, scl, scl, d, CFG)["plume"]


def test_noisy_background_reports_insensitive_not_no_plume():
    b11t, b12t, b11r, b12r, scl, d = _pair()
    rng = np.random.default_rng(5)
    b12t = b12t * (1 + rng.normal(0, 0.09, b12t.shape))   # 9% noise: threshold > plume_max_delta
    r = methane_screen(b11t, b12t, b11r, b12r, scl, scl, d, CFG)
    assert r["sensitive"] is False and not r["plume"] and r["note"] == "insensitive_noisy_background"
