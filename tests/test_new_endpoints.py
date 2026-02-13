"""Tests for new meteorological endpoints."""
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_severe_weather_parameters():
    """Test severe weather parameter endpoint."""
    response = client.get("/analysis/severe-wx", params={
        "lat": 35.0,
        "lon": -97.0,
        "model": "HRRR",
        "cycle": "12Z",
        "f_hour": 3
    })
    assert response.status_code == 200
    data = response.json()
    
    # Check structure
    assert "severe_parameters" in data
    assert "shear" in data
    assert "storm_motion" in data
    assert "thermodynamics" in data
    assert "grounding" in data
    
    # Check severe parameters
    assert "stp" in data["severe_parameters"]
    assert "scp" in data["severe_parameters"]
    assert "ehi_0_1km" in data["severe_parameters"]
    assert "ehi_0_3km" in data["severe_parameters"]
    assert "interpretation" in data["severe_parameters"]
    
    # Check shear
    assert "bulk_0_1km_kts" in data["shear"]
    assert "bulk_0_6km_kts" in data["shear"]
    assert "srh_0_3km_m2s2" in data["shear"]
    
    # Check storm motion
    assert "bunkers_right" in data["storm_motion"]
    assert "bunkers_left" in data["storm_motion"]


def test_hodograph():
    """Test hodograph endpoint."""
    response = client.get("/analysis/hodograph", params={
        "lat": 40.0,
        "lon": -100.0,
        "model": "RAP"
    })
    assert response.status_code == 200
    data = response.json()
    
    # Check structure
    assert "hodograph" in data
    assert "interpretation" in data
    assert "grounding" in data
    
    # Check hodograph levels
    assert isinstance(data["hodograph"], list)
    assert len(data["hodograph"]) > 0
    
    # Check first level has required fields
    level = data["hodograph"][0]
    assert "height_m" in level
    assert "wind_dir" in level
    assert "wind_spd_kts" in level
    assert "u_component" in level
    assert "v_component" in level


def test_ensemble_statistics():
    """Test ensemble statistics endpoint."""
    response = client.get("/ensemble/stats", params={
        "lat": 42.0,
        "lon": -85.0,
        "cycle": "00Z",
        "f_hour": 48,
        "variable": "t2m"
    })
    assert response.status_code == 200
    data = response.json()
    
    # Check structure
    assert "ensemble_statistics" in data
    assert "probabilities" in data
    assert "spread_info" in data
    assert "grounding" in data
    
    # Check statistics
    stats = data["ensemble_statistics"]
    assert "mean" in stats
    assert "median" in stats
    assert "std_dev" in stats
    assert "min" in stats
    assert "max" in stats
    assert stats["member_count"] == 31
    
    # Check spread info
    assert "spread_category" in data["spread_info"]
    assert data["spread_info"]["spread_category"] in ["low", "moderate", "high"]


def test_enhanced_synoptic_patterns():
    """Test comprehensive weather scan returns all categories of interesting weather."""
    response = client.get("/scan/synoptic-patterns", params={
        "model": "GFS",
        "cycle": "12Z",
        "f_hour": 6
    })
    assert response.status_code == 200
    data = response.json()
    
    # Check all major categories are present
    assert "synoptic_features" in data
    assert "heavy_precipitation" in data
    assert "severe_weather" in data
    assert "winter_weather" in data
    assert "fire_weather" in data
    assert "tropical" in data
    assert "temperature_extremes" in data
    assert "scan_summary" in data
    
    # GROUNDING VERIFICATION - Critical for AI agents to know WHEN data is from
    assert "grounding" in data
    grounding = data["grounding"]
    assert "model" in grounding
    assert grounding["model"] == "GFS"
    assert "cycle" in grounding
    assert "forecast_hour" in grounding
    assert grounding["forecast_hour"] == 6
    assert "model_init_time" in grounding
    assert "valid_time" in grounding
    assert "scan_execution_time" in grounding
    assert "timeframe_description" in grounding
    assert "data_timestamp" in grounding
    assert "is_analysis" in grounding
    assert "is_forecast" in grounding
    assert grounding["is_forecast"] == True
    
    # Verify scan summary contains key metrics for AI agent decision-making
    summary = data["scan_summary"]
    assert "total_areas_of_interest" in summary
    assert "high_priority_count" in summary
    assert "top_threats" in summary
    assert isinstance(summary["top_threats"], list)
    
    # Check that areas have required AI-agent friendly fields
    if data["severe_weather"]:
        for area in data["severe_weather"]:
            assert "type" in area
            assert "interest_level" in area  # AI can prioritize by this
            assert "centroid" in area or "bbox" in area  # Location for follow-up queries
            assert "description" in area  # Human-readable context
    
    # Verify synoptic features retain enhanced details
    if data["synoptic_features"]:
        for feature in data["synoptic_features"]:
            assert "type" in feature
            assert "interest_level" in feature
            assert "description" in feature
            if feature["type"] == "ridge":
                assert "height_anomaly_m" in feature
            elif feature["type"] == "jet_streak":
                assert "max_wind_kts" in feature


def test_all_new_endpoints_return_grounding():
    """Verify all new endpoints return grounding metadata."""
    endpoints = [
        ("/analysis/severe-wx", {"lat": 35, "lon": -97}),
        ("/analysis/hodograph", {"lat": 35, "lon": -97}),
        ("/ensemble/stats", {"lat": 35, "lon": -97}),
    ]
    
    for endpoint, params in endpoints:
        response = client.get(endpoint, params=params)
        assert response.status_code == 200
        data = response.json()
        assert "grounding" in data, f"Missing grounding in {endpoint}"
        assert "data_source" in data["grounding"]
