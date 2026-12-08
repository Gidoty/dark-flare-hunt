"""Combine VIIRS timeline state and Sentinel-2 scene results into the four review classes.

Every class is a candidate for expert review, never a finding about an operator.
"""
from __future__ import annotations

BURNING = "BURNING"
DARK = "DARK_CANDIDATE"
PLUME = "PLUME_CANDIDATE"
NOT_ASSESSABLE = "NOT_ASSESSABLE"
NO_FLAG = "NO_FLAG"        # neutral: assessable, nothing to flag. Not one of the four review classes.

PRIORITY = [PLUME, DARK, BURNING, NO_FLAG, NOT_ASSESSABLE]


def classify_scene(*, s2_assessable: bool, s2_hot: bool, s2_plume: bool,
                   viirs_active: bool, viirs_in_gap: bool, s2_reason: str = "") -> tuple[str, str]:
    """Class and basis for one site on one Sentinel-2 scene date.

    viirs_active / viirs_in_gap describe the VIIRS month containing the scene date.
    Order matters: a hot spot is direct evidence of heat; a daytime plume without a hot spot is
    flagged for review; VIIRS night heat in the month means the site is flaring; a sustained
    VIIRS gap at a previously persistent site is a dark candidate.
    """
    if s2_assessable and s2_hot:
        return BURNING, "s2_hotspot"
    if s2_assessable and s2_plume:
        return PLUME, "s2_methane_screen"
    if viirs_active:
        return BURNING, "viirs_night_heat"
    if viirs_in_gap:
        return DARK, "viirs_gap+s2_no_hotspot" if s2_assessable else "viirs_gap_only"
    if not s2_assessable:
        return NOT_ASSESSABLE, s2_reason or "s2_not_assessable"
    return NO_FLAG, "s2_assessable_no_signal"


def classify_month(*, viirs_active: bool, viirs_in_gap: bool, region_assessable: bool) -> tuple[str, str]:
    """Class for a VIIRS-only site-month row."""
    if viirs_active:
        return BURNING, "viirs_night_heat"
    if viirs_in_gap:
        return DARK, "viirs_gap"
    if not region_assessable:
        return NOT_ASSESSABLE, "viirs_regional_detectability_low"
    return NO_FLAG, "viirs_inactive_no_persistent_history_or_short_gap"


def site_class(records: list[str]) -> str:
    """Highest-priority class among a site's records for the monitored year."""
    present = set(records)
    for c in PRIORITY:
        if c in present:
            return c
    return NOT_ASSESSABLE
