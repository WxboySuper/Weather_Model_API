"""Tests for new audit-identified endpoints."""
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_forecast_time_series():
    """Test time series forecast endpoint."""
    response = client.get("/forecast/time-series", params={
        "lat": 35.0,
        "lon": -97.0,
        "model": "GFS",
        "start_hour": 0,
        "end_hour": 24,
        "interval": 6
    })
    assert response.status_code == 200
    
    data = response.json()
    assert "time_series" in data
    assert "grounding" in data
    
    # Should have 5 data points (0, 6, 12, 18, 24)
    assert len(data["time_series"]) == 5
    
    # Each point should have f_hour, valid_time, and values
    for point in data["time_series"]:
        assert "f_hour" in point
        assert "valid_time_utc" in point
        assert "values" in point
        assert "t2m" in point["values"]
    
    # Verify grounding
    assert data["grounding"]["start_hour"] == 0
    assert data["grounding"]["end_hour"] == 24
    assert data["grounding"]["interval_hours"] == 6


def test_forecast_batch():
    """Test batch forecast endpoint."""
    locations = [
        {"lat": 35.0, "lon": -97.0, "label": "Oklahoma City"},
        {"lat": 40.0, "lon": -105.0, "label": "Denver"},
        {"lat": 30.0, "lon": -90.0, "label": "New Orleans"}
    ]
    
    response = client.post("/forecast/batch", json=locations, params={
        "model": "HRRR",
        "f_hour": 6
    })
    assert response.status_code == 200
    
    data = response.json()
    assert "results" in data
    assert data["batch_size"] == 3
    
    # Each result should have location and forecast
    for result in data["results"]:
        assert "location" in result
        assert "forecast" in result
        assert "val" in result["forecast"]


def test_fire_weather_endpoint():
    """Test fire weather analysis endpoint."""
    response = client.get("/analysis/fire-wx", params={
        "lat": 34.5,
        "lon": -105.5,
        "model": "GFS",
        "f_hour": 0
    })
    assert response.status_code == 200
    
    data = response.json()
    
    # Check structure
    assert "haines_index" in data
    assert "ventilation" in data
    assert "surface_conditions" in data
    assert "critical_thresholds" in data
    assert "fire_danger_rating" in data
    assert "grounding" in data
    
    # Check Haines Index
    haines = data["haines_index"]
    assert "value" in haines
    assert "level" in haines
    assert haines["level"] in ["low", "moderate", "high"]
    assert 2 <= haines["value"] <= 6
    
    # Check ventilation
    vent = data["ventilation"]
    assert "rate" in vent
    assert "category" in vent
    assert vent["category"] in ["poor", "moderate", "good"]
    
    # Check fire danger rating
    assert data["fire_danger_rating"] in ["low", "moderate", "high", "very_high", "extreme"]


def test_enhanced_sounding_stability_indices():
    """Test that sounding includes all stability indices."""
    response = client.get("/analysis/sounding", params={
        "lat": 35.0,
        "lon": -97.0,
        "model": "RAP"
    })
    assert response.status_code == 200
    
    data = response.json()
    
    # Check new stability_indices structure
    assert "stability_indices" in data
    indices = data["stability_indices"]
    
    # Check all indices present
    assert "cape" in indices
    assert "cin" in indices
    assert "lifted_index" in indices
    assert "k_index" in indices
    assert "total_totals" in indices
    
    # Check interpretations
    assert "interpretation" in indices
    interp = indices["interpretation"]
    
    if indices["lifted_index"] is not None:
        assert interp["lifted_index"] in [
            "very_unstable", "unstable", "slightly_unstable", "stable"
        ]
    
    if indices["k_index"] is not None:
        assert interp["k_index"] in [
            "no_storms", "isolated_storms", "scattered_storms", 
            "numerous_storms", "severe_threat"
        ]
    
    if indices["total_totals"] is not None:
        assert interp["total_totals"] in [
            "no_storms", "isolated_storms", "scattered_storms",
            "strong_storms", "severe_likely"
        ]
    
    # Backward compatibility - old keys still present
    assert "cape" in data
    assert "cin" in data


def test_fire_weather_scan_integration():
    """Test that scan can identify fire weather and fire-wx endpoint provides details."""
    # Get scan
    scan = client.get("/scan/synoptic-patterns", params={"model": "GFS"}).json()
    
    # Check fire weather category exists
    assert "fire_weather" in scan
    
    # If there are fire weather areas, test detailed endpoint
    if scan["fire_weather"]:
        area = scan["fire_weather"][0]
        assert "centroid" in area
        lat, lon = area["centroid"]
        
        # Get detailed fire weather
        details = client.get("/analysis/fire-wx", params={
            "lat": lat, "lon": lon
        }).json()
        
        assert "haines_index" in details
        assert "fire_danger_rating" in details


def test_time_series_trend_analysis():
    """Test time series enables trend analysis."""
    response = client.get("/forecast/time-series", params={
        "lat": 35.0,
        "lon": -97.0,
        "model": "HRRR",
        "start_hour": 0,
        "end_hour": 18,
        "interval": 3
    })
    assert response.status_code == 200
    
    data = response.json()
    temps = [point["values"]["t2m"] for point in data["time_series"]]
    
    # Should have 7 points (0, 3, 6, 9, 12, 15, 18)
    assert len(temps) == 7
    
    # All temps should be numeric
    assert all(isinstance(t, (int, float)) for t in temps)
    
    # Trend analysis possible - can compute max, min, range
    temp_max = max(temps)
    temp_min = min(temps)
    temp_range = temp_max - temp_min
    
    assert temp_range >= 0  # Range should be non-negative


def test_all_new_endpoints_have_grounding():
    """Verify all new endpoints return grounding metadata."""
    endpoints = [
        ("/forecast/time-series", {"lat": 35, "lon": -97}),
        ("/analysis/fire-wx", {"lat": 34.5, "lon": -105.5}),
    ]
    
    for endpoint, params in endpoints:
        response = client.get(endpoint, params=params)
        assert response.status_code == 200
        data = response.json()
        assert "grounding" in data or any("grounding" in v for v in data.values() if isinstance(v, dict))
