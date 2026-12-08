from dfh.classify import (BURNING, DARK, NO_FLAG, NOT_ASSESSABLE, PLUME, classify_month,
                          classify_scene, site_class)


def scene(**kw):
    base = dict(s2_assessable=True, s2_hot=False, s2_plume=False, viirs_active=False,
                viirs_in_gap=False, s2_reason="")
    base.update(kw)
    return classify_scene(**base)


def test_hotspot_is_burning():
    assert scene(s2_hot=True) == (BURNING, "s2_hotspot")


def test_hotspot_ignored_when_scene_not_assessable():
    assert scene(s2_assessable=False, s2_hot=True, s2_reason="cloud") == (NOT_ASSESSABLE, "cloud")


def test_plume_without_hotspot_is_flagged():
    assert scene(s2_plume=True)[0] == PLUME


def test_plume_flag_needs_assessable_scene():
    assert scene(s2_assessable=False, s2_plume=True, s2_reason="cloud")[0] == NOT_ASSESSABLE


def test_viirs_heat_in_month_is_burning_even_when_s2_clear_no_hotspot():
    assert scene(viirs_active=True) == (BURNING, "viirs_night_heat")


def test_viirs_gap_with_clear_s2_is_dark_candidate():
    assert scene(viirs_in_gap=True) == (DARK, "viirs_gap+s2_no_hotspot")


def test_viirs_gap_with_cloudy_s2_is_still_dark_candidate_but_weaker_basis():
    assert scene(viirs_in_gap=True, s2_assessable=False, s2_reason="cloud") == (DARK, "viirs_gap_only")


def test_s2_hotspot_overrides_viirs_gap():
    assert scene(viirs_in_gap=True, s2_hot=True)[0] == BURNING


def test_cloudy_scene_without_viirs_context_is_not_assessable():
    assert scene(s2_assessable=False, s2_reason="cloud") == (NOT_ASSESSABLE, "cloud")


def test_clear_scene_no_signal_no_history_is_no_flag():
    assert scene()[0] == NO_FLAG


def test_month_classes():
    assert classify_month(viirs_active=True, viirs_in_gap=False, region_assessable=True)[0] == BURNING
    assert classify_month(viirs_active=False, viirs_in_gap=True, region_assessable=True)[0] == DARK
    assert classify_month(viirs_active=False, viirs_in_gap=False, region_assessable=False)[0] == NOT_ASSESSABLE
    assert classify_month(viirs_active=False, viirs_in_gap=False, region_assessable=True)[0] == NO_FLAG


def test_site_class_priority():
    assert site_class([BURNING, NOT_ASSESSABLE]) == BURNING
    assert site_class([BURNING, DARK, NOT_ASSESSABLE]) == DARK
    assert site_class([DARK, PLUME]) == PLUME
    assert site_class([NOT_ASSESSABLE]) == NOT_ASSESSABLE
    assert site_class([]) == NOT_ASSESSABLE
