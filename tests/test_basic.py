from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_forecast_point_basic():
    r = client.get("/v1/forecast/point?lat=37.7749&lon=-122.4194")
    assert r.status_code == 200
    data = r.json()
    assert data.get("api_version") == "v1"
    assert "val" in data
    assert "grounding" in data
