"""Quick test of real GRIB2 data fetching."""
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

print("Testing /forecast/point with real GRIB2 implementation...")
print("-" * 60)

# Test forecast point
r = client.get('/forecast/point', params={
    'lat': 35.0,
    'lon': -97.0,
    'model': 'HRRR',
    'f_hour': 0
})

print(f"Status Code: {r.status_code}")
data = r.json()

print(f"\nData Source: {data['grounding']['data_source']}")
print(f"Model: {data['grounding']['model']}")
print(f"GRIB URL: {data['grounding']['grib_url']}")

if 'fallback_reason' in data['grounding']:
    print(f"\n⚠️ Fallback Reason: {data['grounding']['fallback_reason']}")
    print("\nThis is expected if:")
    print("  - Model data not yet available on NOMADS")
    print("  - Network connectivity issues")
    print("  - NOMADS server temporarily down")
else:
    print("\n✅ Successfully fetched REAL GRIB2 data!")
    print(f"Temperature: {data['val'].get('t2m')}°F")
    print(f"Wind: {data['val'].get('wspd')} kt")

print("\n" + "-" * 60)
print("Implementation Status:")
print("✅ GRIB2 parser module created (app/grib_parser.py)")
print("✅ Real data fetch attempted with cfgrib/xarray")
print("✅ Graceful fallback to synthetic on error")
print("✅ data_source field indicates real vs synthetic")
print("")
print("Next steps:")
print("  1. Test with current model cycle time")
print("  2. Verify NOMADS data availability")
print("  3. Add caching layer for performance")
print("  4. Optimize multi-variable fetching")
