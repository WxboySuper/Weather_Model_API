# DEVELOPMENT PROMPT: NIMBUS WEATHER MODEL API (NWM-API)

## OBJECTIVE
Build a high-performance Python-based API that serves as a "Truth Layer" for the Nimbus AI agent. The API must process raw GRIB2 data from NOMADS (NOAA) for the RAP, HRRR, and GFS models, grounding the agent’s reasoning in verified data and pre-calculated meteorological insights.

---

## 1. CORE ARCHITECTURAL REQUIREMENTS
- SOURCE: Pull data via NOMADS (primary) or AWS S3 NOAA Big Data (backup) using GRIB2 byte-range slicing (IDX files) to minimize latency/bandwidth.
- TOKEN MINIMALISM: Standardize variable names (e.g., t2m, dw2m, cape) and flatten JSON objects.
- PROOF OF ORIGIN: Every response MUST include a `grounding` object with: `model`, `cycle`, `f_hour`, `valid_time_utc`.
- TIERED LOGIC:
    - RAP (13km): Default for <1h "right-now" dynamics and vertical analysis.
    - HRRR (3km): Default for 1-18h convective/local details.
    - GFS (0.25deg): Default for 18h to 10-day synoptic/global trends.

---

## 2. INFRASTRUCTURE & SYNC ENDPOINTS

### [EP1] GET /system/status
DESCRIPTION: Returns ingestion status and estimated arrival times for the next model runs.
LOGIC: Compare NOMADS timestamps against known schedules (e.g., HRRR arrives ~55 mins past the hour).
FIELDS: `last_cycle`, `next_est_utc`, `sync_delay_mins`.

---

## 3. GROUNDING & POINT-SPECIFIC ENDPOINTS

### [EP2] GET /forecast/summary/{lat}/{lon}
DESCRIPTION: The primary "Discovery" tool for Nimbus.
LOGIC:
- Near-Term (0-1h): RAP surface/dynamic data.
- Short-Term (1-18h): HRRR hourly surface & convective trends.
- Long-Term (18h-240h): GFS daily highs, lows, and precip probabilities.
- Compiles all 3 datasources into a single comprehensive summary json response with all the key data points for the requested lat/lon for a basic forecast overview.


### [EP3] GET /forecast/point
DESCRIPTION: Specific interpolated values for a single point.
PARAMS: `lat`, `lon`, `model` (auto-detect), `f_hour`.
VARIABLES: `t2m` (2m Temp), `dw2m` (2m Dewpoint), `wspd` (Wind Spd), `wdir` (Wind Dir), `gust` (10m Gust), `mslp` (Pressure), `cape` (Surface CAPE), `ref` (Sim. Reflectivity).

---

## 4. CONUS-WIDE ANOMALY & PATTERN SCANNING (THE "INTERESTING WEATHER" ENGINE)

### [EP4] GET /scan/anomalies
DESCRIPTION: Scans the entire CONUS grid to identify significant meteorological features. This endpoint must perform the heavy lifting of grid-math to return only high-value "hits."
THRESHOLDS FOR DETECTION:
- CONVECTIVE: `cape` >= 500 J/kg AND `0-6km_shear` >= 30kts (Severe potential).
- PRECIPITATION: `qpf` > 1.0" in 6hrs OR `total_precipitable_water` > 150% of climatological normal (Atmospheric Rivers).
- THERMAL: `temp_2m` anomaly > 15°F from seasonal normal (Heatwaves/Cold snaps).
- SNOWFALL: `snow_depth_change` > 2" in 6hrs.
- PRESSURE: `mslp_change_3h` > 4mb (Rapid cyclogenesis/Cold front passage).

### [EP5] GET /scan/synoptic-patterns
DESCRIPTION: Analyzes upper-level data to detect large-scale drivers.
LOGIC:
- TROUGHS/RIDGES: Use 500mb `geopotential_height` gradients to locate axis lines.
- JET STREAM: Scan 250mb winds for speeds > 100kts.
- VORTICITY: Locate 500mb positive vorticity advection (PVA) centers.
RETURN: A list of "Features" with lat/lon centroids and intensity values.

---

## 5. ADVANCED METEOROLOGICAL PROCESSING

### [EP6] GET /analysis/compare
DESCRIPTION: Analyzes "Trend" or "Agreement."
- MODE: `cycle_diff` (e.g., Is 18z HRRR wetter than 12z HRRR?).
- MODE: `model_diff` (e.g., Does GFS agree with NAM on the 500mb trough position?).

### [EP7] GET /analysis/sounding
DESCRIPTION: Provides a simplified vertical profile.
DATA: Arrays of `[P, T, Td, Wind]` at 1000, 925, 850, 700, 500, 300, 250mb.
USE CASE: Identify capping inversions (CIN), dry air slots, and steering flow.

### [EP8] GET /analysis/precip-type
DESCRIPTION: Solves the "rain vs snow" problem using model thickness (1000-500mb) and surface wet-bulb temps.
RETURN: `type` (Rain, Snow, Sleet, Freezing Rain), `confidence_pct`.

---

## 6. RESPONSE SCHEMA (TOKEN OPTIMIZED)
Example for /forecast/point:
```json
{
  "val": {"t2m": 72.1, "dw2m": 62.4, "wspd": 12, "wdir": 180, "gust": 22, "cape": 1450},
  "src": {"m": "HRRR", "c": "12z", "f": 3, "v": "2026-02-10T15:00Z"}
}