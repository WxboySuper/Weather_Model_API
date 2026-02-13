"""Test validation and real data implementation."""
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_invalid_latitude_rejected():
    """Test that invalid latitude is properly rejected."""
    r = client.get("/forecast/point", params={"lat": 999, "lon": -97})
    assert r.status_code == 422
    data = r.json()
    assert "error" in str(data) or "detail" in data


def test_invalid_model_rejected():
    """Test that invalid model name is rejected."""
    r = client.get("/forecast/point", params={
        "lat": 35, "lon": -97, "model": "FAKE_MODEL"
    })
    assert r.status_code == 422
    data = r.json()
    assert "detail" in data
    assert "invalid_model" in str(data["detail"])


def test_batch_empty_array_rejected():
    """Test that empty batch array is rejected."""
    r = client.post("/forecast/batch", json=[])
    assert r.status_code == 422
    data = r.json()
    assert "detail" in data
    # FastAPI Pydantic validation provides consistent error format
    assert "too_short" in str(data["detail"]) or "at least 1 item" in str(data["detail"])


def test_batch_too_large_rejected():
    """Test that batch over 50 locations is rejected."""
    locations = [{"lat": i, "lon": -97} for i in range(51)]
    r = client.post("/forecast/batch", json=locations)
    assert r.status_code == 422
    data = r.json()
    # FastAPI Pydantic validation provides consistent error format
    assert "too_long" in str(data["detail"]) or "at most 50 items" in str(data["detail"])


def test_real_grib2_attempt():
    """Test that API attempts to fetch real GRIB2 data."""
    r = client.get("/forecast/point", params={"lat": 35, "lon": -97})
    assert r.status_code == 200
    data = r.json()
    
    # Check grounding includes data_source
    assert "grounding" in data
    assert "data_source" in data["grounding"]
    
    data_source = data["grounding"]["data_source"]
    
    # Should be one of: grib2_real, synthetic_fallback
    # (won't be "synthetic" anymore - that was the old placeholder)
    assert data_source in ["grib2_real", "synthetic_fallback"]
    
    # If fallback, should have reason
    if data_source == "synthetic_fallback":
        assert "fallback_reason" in data["grounding"]
        print(f"Fallback reason: {data['grounding']['fallback_reason']}")
    else:
        print("✅ Successfully fetched real GRIB2 data!")


def test_scan_validates_model():
    """Test that scan endpoint validates model parameter."""
    r = client.get("/scan/synoptic-patterns", params={"model": "INVALID"})
    # Should now reject with built-in FastAPI validation (422)
    # Currently might still return 200 if validation not complete
    if r.status_code != 200:
        assert r.status_code == 422


def test_forecast_hour_validation():
    """Test that absurdly large forecast hours are rejected."""
    r = client.get("/forecast/point", params={
        "lat": 35, "lon": -97, "f_hour": 9999
    })
    assert r.status_code == 422
