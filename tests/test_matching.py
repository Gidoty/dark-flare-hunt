import pandas as pd
import pytest

from dfh.geo import haversine_m, match_detections


def test_haversine_one_degree_latitude():
    assert haversine_m(0, 0, 1, 0) == pytest.approx(111195, rel=1e-3)


def test_match_respects_radius():
    sites = pd.DataFrame({"site_id": ["a"], "lat": [5.0], "lon": [6.0]})
    # ~0.0045 deg lat is ~500 m; 0.02 deg is ~2.2 km
    dets = pd.DataFrame({"latitude": [5.0045, 5.02], "longitude": [6.0, 6.0],
                         "acq_date": ["2025-01-01", "2025-01-01"]})
    m = match_detections(sites, dets, 750)
    assert len(m) == 1 and m.iloc[0].dist_m < 750 and m.iloc[0].site_id == "a"


def test_match_empty_inputs():
    sites = pd.DataFrame({"site_id": ["a"], "lat": [5.0], "lon": [6.0]})
    dets = pd.DataFrame({"latitude": [], "longitude": [], "acq_date": []})
    assert match_detections(sites, dets, 750).empty


def test_detection_matches_each_site_in_range():
    sites = pd.DataFrame({"site_id": ["a", "b"], "lat": [5.0, 5.001], "lon": [6.0, 6.0]})
    dets = pd.DataFrame({"latitude": [5.0005], "longitude": [6.0], "acq_date": ["2025-01-01"]})
    assert sorted(match_detections(sites, dets, 750).site_id) == ["a", "b"]
