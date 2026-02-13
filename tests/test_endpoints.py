from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_docs_and_manifest():
    r = client.get("/v1/openapi.yaml")
    assert r.status_code == 200
    assert "openapi" in r.text

    r2 = client.get("/v1/agent-manifest")
    assert r2.status_code == 200
    assert r2.json().get("name") == "nimbus-weather-model-api"


def test_forecast_endpoints():
    r = client.get("/v1/forecast/point?lat=37.7749&lon=-122.4194")
    assert r.status_code == 200
    d = r.json()
    assert "api_version" in d and "val" in d and "grounding" in d

    r2 = client.get("/v1/forecast/summary/37.7749/-122.4194")
    assert r2.status_code == 200
    s = r2.json()
    assert s.get("api_version") == "v1"
    assert "near" in s and "short" in s and "long" in s


def test_system_and_metrics():
    r = client.get("/v1/system/status")
    assert r.status_code == 200
    r = client.get("/v1/system/health")
    assert r.status_code == 200
    r = client.get("/v1/system/metrics")
    assert r.status_code == 200


def test_other_endpoints():
    r = client.get("/v1/scan/synoptic-patterns")
    assert r.status_code == 200
    r = client.get("/v1/analysis/compare?mode=model_diff")
    assert r.status_code == 200
    r = client.get("/v1/analysis/sounding?lat=37.0&lon=-122.0")
    assert r.status_code == 200
    r = client.get("/v1/analysis/precip-type?lat=37.0&lon=-122.0")
    assert r.status_code == 200
    r = client.get("/v1/data/grib?model=HRRR&cycle=12Z&f_hour=0")
    assert r.status_code == 200
    r = client.get("/v1/metadata/variables")
    assert r.status_code == 200


def test_missing_docs():
    # Test accessing non-existent endpoint
    r = client.get("/v1/nonexistent/endpoint")
    assert r.status_code == 404


def test_openapi_and_manifest_missing(monkeypatch):
    import os

    def fake_exists(path):
        if path.endswith("openapi.yaml") or path.endswith("agent-manifest.json"):
            return False
        return True

    monkeypatch.setattr(os.path, "exists", fake_exists)

    r = client.get("/v1/openapi.yaml")
    assert r.status_code == 404
    r2 = client.get("/v1/agent-manifest")
    assert r2.status_code == 404
