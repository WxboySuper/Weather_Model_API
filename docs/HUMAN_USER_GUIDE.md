# Nimbus Weather Model API - Human User Guide

## Overview

Nimbus is a RESTful API that provides access to numerical weather prediction model data in an efficient, structured format. Whether you're building weather applications, conducting research, or just exploring meteorology, this API simplifies access to GRIB2 model data from major forecast systems.

## What This API Does

- **Fetches weather model data** from HRRR, RAP, GFS, NAM, and GEFS ensemble models
- **Provides meteorological analysis** including atmospheric soundings, severe weather parameters, and precipitation type determination
- **Scans for interesting weather** across CONUS automatically (severe storms, heavy snow, fire weather, etc.)
- **Offers multi-model comparisons** to assess forecast agreement and uncertainty

## Quick Start

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd Weather_Model_API

# Create virtual environment
python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/Mac

# Install dependencies
pip install -r requirements.txt
```

### Running the Server

```bash
# Development mode (auto-reload on code changes)
uvicorn app.main:app --reload --port 8000

# Production mode
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

The API will be available at `http://localhost:8000`

### Your First Request

```bash
# Get current conditions for a location
curl "http://localhost:8000/forecast/point?lat=40.0&lon=-105.0"
```

Response:
```json
{
  "api_version": "v1",
  "val": {
    "t2m": 62.5,
    "dw2m": 45.2,
    "wspd": 12.3,
    "wdir": 225,
    "gust": 17.2,
    "mslp": 1013.25,
    "cape": 850
  },
  "grounding": {
    "model": "RAP",
    "cycle": "14Z",
    "f_hour": 0,
    "valid_time_utc": "2026-02-10T14:00:00Z",
    "data_source": "synthetic"
  }
}
```

## Understanding the Response Structure

All endpoints return JSON with consistent structure:

- **`val`** - The actual weather data (temperature, winds, etc.)
- **`grounding`** - Metadata about the data source (which model, what time, etc.)

This separation ensures you always know where the data came from and can trace it back to the source.

## Core Concepts

### Weather Models

Different models are optimized for different forecast ranges:

| Model | Coverage | Resolution | Update Frequency | Best For |
|-------|----------|------------|------------------|----------|
| **RAP** | North America | 13 km | Hourly | Current conditions, 0-18 hour forecasts |
| **HRRR** | CONUS | 3 km | Hourly | Short-term severe weather, 0-18 hours |
| **NAM** | North America | 12 km | 4x daily (00/06/12/18Z) | Regional forecasts, 0-84 hours |
| **GFS** | Global | 25 km | 4x daily (00/06/12/18Z) | Medium-range forecasts, 0-384 hours |
| **GEFS** | Global | 50 km | 4x daily (00/06/12/18Z) | Ensemble (uncertainty), 0-384 hours |

### Model Cycles

Models run at specific times:
- **Hourly models** (RAP, HRRR): Run every hour (00Z, 01Z, 02Z, etc.)
- **Synoptic models** (NAM, GFS, GEFS): Run every 6 hours (00Z, 06Z, 12Z, 18Z)

### Forecast Hours

`f_hour` indicates hours from model initialization:
- `f_hour=0`: Analysis (model's "now")
- `f_hour=6`: 6 hours into the future
- `f_hour=48`: 48 hours (2 days) into the future

### Data Latency

Models aren't instantly available after their cycle time:
- **RAP**: Available ~27 minutes after cycle
- **HRRR**: Available ~47 minutes after cycle  
- **NAM**: Available ~1.5 hours after cycle
- **GFS/GEFS**: Available ~3.5-4.5 hours after cycle

Check `/system/status` to see the latest available data.

## Common Use Cases

### 1. Get Weather for a Specific Location

```bash
# Current conditions
curl "http://localhost:8000/forecast/point?lat=35.0&lon=-97.0&f_hour=0"

# 6-hour forecast
curl "http://localhost:8000/forecast/point?lat=35.0&lon=-97.0&f_hour=6"

# High-resolution short-term (use HRRR)
curl "http://localhost:8000/forecast/point?lat=35.0&lon=-97.0&model=HRRR&f_hour=3"

# Long-range (use GFS)
curl "http://localhost:8000/forecast/point?lat=35.0&lon=-97.0&model=GFS&f_hour=120"
```

### 2. Multi-Model Summary

Get a complete picture from multiple models in one request:

```bash
curl "http://localhost:8000/forecast/summary/40.0/-105.0"
```

Returns:
- **near**: RAP analysis (current conditions)
- **short**: HRRR 6-hour forecast
- **long**: GFS 48-hour forecast

### 3. Check What Data is Available

```bash
curl "http://localhost:8000/system/status"
```

Shows which model cycles are available and when the next data will arrive.

### 4. Get Atmospheric Profile (Sounding)

Useful for assessing atmospheric stability, inversions, and severe weather potential:

```bash
curl "http://localhost:8000/analysis/sounding?lat=35.0&lon=-97.0&model=RAP"
```

Returns temperature, dewpoint, and wind at multiple pressure levels plus stability indices (CAPE, CIN, LCL, LFC).

### 5. Determine Precipitation Type

Will it be rain, snow, sleet, or freezing rain?

```bash
curl "http://localhost:8000/analysis/precip-type?lat=40.0&lon=-85.0&model=NAM&f_hour=12"
```

Uses atmospheric thickness and wet-bulb temperature to classify precipitation type.

### 6. Assess Severe Weather Potential

Get comprehensive severe weather diagnostics:

```bash
curl "http://localhost:8000/analysis/severe-wx?lat=35.0&lon=-97.0&model=HRRR"
```

Returns:
- **STP** (Significant Tornado Parameter): >1 = moderate threat, >4 = high threat
- **SCP** (Supercell Composite): >4 = moderate potential, >10 = high potential
- **EHI** (Energy Helicity Index): Combines CAPE and helicity
- **Shear profiles**: 0-1km, 0-3km, 0-6km bulk shear
- **Storm motion**: Bunkers right/left motion vectors

### 7. Scan for Interesting Weather

Instead of checking individual locations, scan the entire CONUS for anything noteworthy:

```bash
curl "http://localhost:8000/scan/synoptic-patterns?model=GFS&cycle=12Z"
```

Returns structured data about:
- Active severe weather areas
- Heavy precipitation zones
- Winter weather threats
- Fire weather conditions
- Tropical development areas
- Synoptic features (ridges, troughs, jet streaks)

Each area includes:
- `interest_level`: "high", "moderate", or "low"
- `centroid` or `bbox`: Geographic location
- `description`: What's happening
- Specific metrics (STP values, snow totals, wind speeds, etc.)

**Use case:** Start here to find areas worth investigating, then drill down with specific endpoints.

### 8. Assess Forecast Uncertainty

Use ensemble statistics to understand forecast confidence:

```bash
curl "http://localhost:8000/ensemble/stats?lat=42.0&lon=-85.0&f_hour=72&variable=t2m"
```

Returns:
- **Ensemble mean**: Best single-value forecast
- **Standard deviation**: Measure of spread/uncertainty
- **Min/max**: Range of possibilities
- **Probabilities**: Chance of exceeding thresholds
- **Confidence assessment**: Low/moderate/high based on spread

### 9. Get Wind Profile (Hodograph)

For storm chasers and severe weather analysis:

```bash
curl "http://localhost:8000/analysis/hodograph?lat=35.0&lon=-97.0&model=RAP"
```

Returns wind vectors (u/v components) at multiple height levels for plotting hodographs to analyze:
- Wind shear
- Storm motion
- Supercell potential
- Deviation (left/right movers)

## Understanding Meteorological Parameters

### Stability Indices

- **CAPE** (Convective Available Potential Energy, J/kg)
  - Measure of atmospheric instability
  - > 1000: Conditionally unstable
  - > 2500: Very unstable, strong updrafts possible
  - > 4000: Extreme instability

- **CIN** (Convective Inhibition, J/kg)
  - Energy needed to overcome cap
  - 0 to -50: Weak cap, convection easily initiated
  - -100 to -200: Moderate cap
  - < -200: Strong cap, convection unlikely

- **LCL** (Lifted Condensation Level, mb or meters)
  - Height where cloud base forms
  - Lower LCL = lower cloud bases = better tornado potential

### Severe Weather Parameters

- **STP** (Significant Tornado Parameter)
  - Combines CAPE, LCL height, helicity, and shear
  - 0-1: Low tornado potential
  - 1-4: Moderate tornado potential
  - \> 4: Significant tornado potential

- **SCP** (Supercell Composite Parameter)
  - Indicates supercell thunderstorm potential
  - < 4: Low potential
  - 4-10: Moderate potential
  - \> 10: High potential

- **Bulk Shear** (knots)
  - Wind speed change with height
  - 0-1km shear > 15 kts: Favorable for tornadoes
  - 0-6km shear > 40 kts: Favorable for organized severe

### Precipitation Type Determination

Based on:
- **1000-500mb thickness**: < 5400m suggests snow
- **Wet-bulb temperature profile**: Determines if precipitation melts/refreezes

Types:
- **Rain**: Warm throughout column
- **Snow**: Below freezing throughout
- **Sleet**: Melts then refreezes
- **Freezing Rain**: Supercooled liquid that freezes on contact
- **Mixed**: Transition zone

## Advanced Usage

### Compare Models

See how different models or cycles compare:

```bash
# Compare HRRR vs RAP
curl "http://localhost:8000/analysis/compare?mode=model_diff&left_model=HRRR&right_model=RAP"

# Compare current cycle vs previous cycle
curl "http://localhost:8000/analysis/compare?mode=cycle_diff&left_cycle=12Z&right_cycle=06Z"
```

### Access Raw GRIB2 URLs

If you want to work with GRIB2 data directly:

```bash
curl "http://localhost:8000/data/grib?model=HRRR&cycle=12Z&f_hour=3"
```

Returns URLs for GRIB2 file and IDX file, which you can use with byte-range requests to fetch specific variables.

## API Documentation

Full OpenAPI 3.0 specification:
```bash
# View OpenAPI YAML
curl "http://localhost:8000/openapi.yaml"

# View in browser (if you have Swagger UI running)
open http://localhost:8000/docs
```

## Monitoring and Health

### Health Check

```bash
curl "http://localhost:8000/system/health"
```

Returns status of database, fetcher, and queue components.

### Metrics (Prometheus Format)

```bash
curl "http://localhost:8000/system/metrics"
```

Provides metrics for monitoring:
- Request count
- Uptime
- Queue depth

## Response Codes

- **200 OK**: Successful request
- **202 Accepted**: Job enqueued (for async operations)
- **400 Bad Request**: Invalid parameters
- **404 Not Found**: Resource not found
- **500 Internal Server Error**: Server error

## Units

By default, the API uses imperial units:
- Temperature: °F
- Wind speed: knots
- Pressure: mb (millibars)
- Precipitation: inches

To request metric units:
```bash
curl "http://localhost:8000/forecast/point?lat=40.0&lon=-105.0&units=metric"
```

## Tips and Best Practices

### 1. Check Data Availability First

Before making forecast requests, check `/system/status` to ensure the model cycle you want is available.

### 2. Choose the Right Model

- **Nowcasting (0-6 hours)**: Use RAP or HRRR
- **Short-term (6-48 hours)**: Use HRRR (CONUS) or NAM
- **Medium-range (3-10 days)**: Use GFS
- **Uncertainty assessment**: Use GEFS ensemble

### 3. Use the Scan Endpoint Efficiently

Don't query random locations hoping to find interesting weather. Use `/scan/synoptic-patterns` first to identify areas worth investigating.

### 4. Understand Model Limitations

- **HRRR**: CONUS only, doesn't cover Alaska/Hawaii/territories
- **RAP**: Better for current conditions than longer forecasts
- **GFS**: Lower resolution than HRRR/RAP, smoother details
- **All models**: Accuracy decreases with forecast length

### 5. Handle Missing Data Gracefully

Models may be delayed or temporarily unavailable. The API currently falls back to synthetic data, but always check the `grounding.data_source` field.

### 6. Rate Limiting Considerations

For production use, implement client-side rate limiting and caching:
- Cache responses for 15-30 minutes (weather doesn't change that fast)
- Don't poll more frequently than the model update frequency
- Use the scan endpoint instead of querying many individual locations

## Example Workflows

### Storm Chasing Workflow

```bash
# 1. Scan for severe weather areas
SCAN=$(curl -s "http://localhost:8000/scan/synoptic-patterns")

# 2. Extract high-interest severe weather areas (using jq)
AREAS=$(echo $SCAN | jq '.severe_weather[] | select(.interest_level == "high")')

# 3. For each area, get detailed parameters
LAT=$(echo $AREAS | jq -r '.centroid[0]' | head -1)
LON=$(echo $AREAS | jq -r '.centroid[1]' | head -1)

# 4. Get severe weather details
curl "http://localhost:8000/analysis/severe-wx?lat=$LAT&lon=$LON&model=HRRR"

# 5. Get hodograph for storm motion
curl "http://localhost:8000/analysis/hodograph?lat=$LAT&lon=$LON&model=RAP"
```

### Winter Weather Workflow

```bash
# 1. Scan for winter weather threats
SCAN=$(curl -s "http://localhost:8000/scan/synoptic-patterns")

# 2. Check winter_weather category
WINTER=$(echo $SCAN | jq '.winter_weather[]')

# 3. For interesting areas, get precipitation type
LAT=40.0
LON=-85.0
curl "http://localhost:8000/analysis/precip-type?lat=$LAT&lon=$LON&model=NAM&f_hour=12"

# 4. Get full sounding to assess temperature profile
curl "http://localhost:8000/analysis/sounding?lat=$LAT&lon=$LON&model=NAM"
```

### Forecast Uncertainty Workflow

```bash
# 1. Get ensemble statistics for day 5 temperature
curl "http://localhost:8000/ensemble/stats?lat=42.0&lon=-85.0&f_hour=120&variable=t2m"

# 2. If spread is high, check multiple models for agreement
curl "http://localhost:8000/analysis/compare?mode=model_diff&left_model=GFS&right_model=NAM"

# 3. Communicate uncertainty appropriately
# High spread = "Low confidence, wide range of outcomes"
# Low spread = "High confidence, models in good agreement"
```

## Troubleshooting

### "Data not available"

**Cause:** Model cycle hasn't finished processing yet  
**Solution:** Check `/system/status` for data availability times, or use a previous cycle

### Coordinates return unexpected data

**Cause:** Coordinates may be outside model domain (e.g., HRRR is CONUS-only)  
**Solution:** Use RAP, NAM, or GFS for locations outside CONUS

### Slow responses

**Cause:** GRIB2 fetching can be slow  
**Solution:** Currently using synthetic data as fallback. For production, implement caching layer and pre-fetch commonly requested areas

### "Synthetic data source"

**Current status:** Real GRIB2 parsing is not yet implemented. The API returns realistic synthetic data based on the model/location/time parameters. All infrastructure for real GRIB2 access is in place (URL generation, byte-range fetching, IDX parsing).

## Further Reading

- **For AI Agents**: See [AI Agent Usage Guide](AI_AGENT_USAGE_GUIDE.md)
- **Technical Details**: See [Meteorological Enhancements](METEOROLOGICAL_ENHANCEMENTS.md)
- **Workflow Diagrams**: See [Workflow Diagrams](WORKFLOW_DIAGRAMS.md)

## Support and Contributing

For issues, questions, or contributions, please refer to the project repository.

## License

[Include license information here]
