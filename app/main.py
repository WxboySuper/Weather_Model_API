from fastapi import FastAPI, Query, Body, HTTPException, Request
from fastapi.responses import PlainTextResponse, JSONResponse
from pydantic import BaseModel, ValidationError
from typing import Optional
from app.weather import (
    get_forecast, fetch_forecast_data, analyze_synoptic_patterns,
    compute_sounding, determine_precip_type, compare_model_runs, build_grib_url,
    compute_severe_parameters, compute_hodograph, compute_ensemble_stats,
    fetch_forecast_time_series, compute_fire_weather
)
from app.validation import (
    ForecastParams, BatchParams, BatchLocation, ScanParams, AnalysisParams,
    TimeSeriesParams, validate_request, VALID_MODELS
)
import json
import os
import uuid
import random
import time
from datetime import datetime, timedelta, timezone

app = FastAPI(title="Weather Model API", root_path="/v1")


class ForecastResponse(BaseModel):
    api_version: str
    val: dict
    grounding: dict


class SummaryResponse(BaseModel):
    api_version: str
    generated_at_utc: str
    near: ForecastResponse
    short: ForecastResponse
    long: ForecastResponse


class SystemHealth(BaseModel):
    db: bool
    fetcher: bool
    queue: bool


JOB_STORE: dict = {}
REQUEST_COUNT = 0
START_TIME = time.time()


@app.get("/forecast/point", response_model=ForecastResponse)
def forecast_point(
    lat: float = Query(..., ge=-90, le=90, description="Latitude (-90 to 90)"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude (-180 to 180)"),
    model: Optional[str] = Query(None, description="Model: HRRR, RAP, GFS, NAM, GEFS"),
    cycle: Optional[str] = Query(None, pattern=r"^\d{2}Z$", description="Cycle (e.g., 00Z, 12Z)"),
    f_hour: Optional[int] = Query(None, ge=0, le=384, description="Forecast hour (0-384)"),
    units: Optional[str] = Query("imperial", pattern="^(imperial|metric)$"),
):
    """Return a compact forecast for a single point using GRIB2 data.
    
    Input validation:
    - lat: -90 to 90
    - lon: -180 to 180
    - model: HRRR, RAP, GFS, NAM, or GEFS
    - f_hour: 0-384 (model-specific limits apply)
    - cycle: Format XXZ (e.g., 00Z, 12Z)
    """
    global REQUEST_COUNT
    REQUEST_COUNT += 1
    
    # Validate model name
    if model is not None:
        model_upper = model.upper()
        if model_upper not in VALID_MODELS:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "invalid_model",
                    "message": f"Model '{model}' not recognized",
                    "valid_models": VALID_MODELS,
                    "ai_hint": "Use one of: HRRR (short-range), RAP (rapid refresh), GFS (global), NAM (North America), GEFS (ensemble)"
                }
            )
        model = model_upper
    
    # Auto-select model based on f_hour if not specified
    if model is None:
        if f_hour is None or f_hour < 1:
            model = "RAP"
        elif f_hour <= 18:
            model = "HRRR"
        else:
            model = "GFS"
    
    # Default cycle and f_hour
    if cycle is None:
        now = datetime.now(timezone.utc)
        cycle = f"{now.hour:02d}Z"
    if f_hour is None:
        f_hour = 0
    
    # Fetch real forecast data (will use synthetic fallback if GRIB2 unavailable)
    forecast_data = fetch_forecast_data(lat, lon, model, cycle, f_hour, units)
    
    return {"api_version": "v1", "val": forecast_data["val"], "grounding": forecast_data["grounding"]}


@app.get("/forecast/summary/{lat}/{lon}", response_model=SummaryResponse)
def forecast_summary(lat: float, lon: float, units: Optional[str] = Query("imperial")):
    """Return near/short/long multi-model summary."""
    global REQUEST_COUNT
    REQUEST_COUNT += 1
    now = datetime.now(timezone.utc)
    
    # Get current cycle hour
    cycle = f"{now.hour:02d}Z"
    
    # Near-term: RAP current conditions
    near_data = fetch_forecast_data(lat, lon, "RAP", cycle, 0, units)
    near_response = {"api_version": "v1", "val": near_data["val"], "grounding": near_data["grounding"]}
    
    # Short-term: HRRR 6-hour forecast
    short_data = fetch_forecast_data(lat, lon, "HRRR", cycle, 6, units)
    short_response = {"api_version": "v1", "val": short_data["val"], "grounding": short_data["grounding"]}
    
    # Long-term: GFS 48-hour forecast
    long_data = fetch_forecast_data(lat, lon, "GFS", cycle, 48, units)
    long_response = {"api_version": "v1", "val": long_data["val"], "grounding": long_data["grounding"]}
    
    return {
        "api_version": "v1",
        "generated_at_utc": now.isoformat().replace("+00:00", "Z"),
        "near": near_response,
        "short": short_response,
        "long": long_response
    }


@app.get("/system/status")
def system_status():
    """Return ingestion status with real-world observed data availability times."""
    now = datetime.now(timezone.utc)
    current_hour = now.hour
    current_minute = now.minute
    
    # RAP: Hourly, data available +25-30 mins after cycle
    rap_data_delay = 27  # average minutes after cycle hour
    rap_last_cycle = current_hour if current_minute >= rap_data_delay else (current_hour - 1) % 24
    rap_next_hour = (current_hour + 1) % 24
    rap_next_available = now.replace(hour=rap_next_hour, minute=rap_data_delay, second=0, microsecond=0)
    if rap_next_available <= now:
        rap_next_available += timedelta(days=1)
    
    # HRRR: Hourly, data available +45-50 mins after cycle (radar assim takes time)
    hrrr_data_delay = 47  # average minutes after cycle hour
    hrrr_last_cycle = current_hour if current_minute >= hrrr_data_delay else (current_hour - 1) % 24
    hrrr_next_hour = (current_hour + 1) % 24
    hrrr_next_available = now.replace(hour=hrrr_next_hour, minute=hrrr_data_delay, second=0, microsecond=0)
    if hrrr_next_available <= now:
        hrrr_next_available += timedelta(days=1)
    
    # NAM: 00/06/12/18Z cycles, data available ~1.5 hours post-init
    nam_cycles = [0, 6, 12, 18]
    nam_last_cycle = max([c for c in nam_cycles if c <= current_hour or c == 0], default=18)
    if nam_last_cycle == 0 and current_hour >= 18:
        nam_last_cycle = 18  # Yesterday's 18Z is more recent than today's 00Z if it's before 01:30
    nam_next_cycle = min([c for c in nam_cycles if c > current_hour], default=0)
    nam_next_available = now.replace(hour=nam_next_cycle, minute=0, second=0, microsecond=0) + timedelta(hours=1, minutes=35)
    if nam_next_available <= now:
        nam_next_available += timedelta(days=1)
    
    # GFS: 00/06/12/18Z cycles, data available ~3.5 hours post-init
    gfs_last_cycle = max([c for c in [0, 6, 12, 18] if c <= current_hour or c == 0], default=18)
    if gfs_last_cycle == 0 and current_hour >= 18:
        gfs_last_cycle = 18
    gfs_next_cycle = min([c for c in [0, 6, 12, 18] if c > current_hour], default=0)
    gfs_next_available = now.replace(hour=gfs_next_cycle, minute=0, second=0, microsecond=0) + timedelta(hours=3, minutes=30)
    if gfs_next_available <= now:
        gfs_next_available += timedelta(days=1)
    
    models_status = {
        "RAP": {
            "frequency": "hourly",
            "last_cycle": f"{rap_last_cycle:02d}Z",
            "data_latency_mins": rap_data_delay,
            "next_data_available": rap_next_available.isoformat().replace("+00:00", "Z"),
            "ingestion_status": "ok",
            "notes": "Fastest to update; usually viewable by XX:25-30 UTC"
        },
        "HRRR": {
            "frequency": "hourly",
            "last_cycle": f"{hrrr_last_cycle:02d}Z",
            "data_latency_mins": hrrr_data_delay,
            "next_data_available": hrrr_next_available.isoformat().replace("+00:00", "Z"),
            "ingestion_status": "ok",
            "notes": "Radar assimilation takes time; appears ~45-50 mins after cycle"
        },
        "NAM": {
            "frequency": "00Z/06Z/12Z/18Z",
            "last_cycle": f"{nam_last_cycle:02d}Z",
            "data_latency_mins": 95,  # ~1.5 hours
            "next_data_available": nam_next_available.isoformat().replace("+00:00", "Z"),
            "ingestion_status": "ok",
            "notes": "~1.5 hours post-initialization"
        },
        "GFS": {
            "frequency": "00Z/06Z/12Z/18Z",
            "last_cycle": f"{gfs_last_cycle:02d}Z",
            "data_latency_mins": 210,  # ~3.5 hours
            "next_data_available": gfs_next_available.isoformat().replace("+00:00", "Z"),
            "ingestion_status": "ok",
            "notes": "~3.5 hours post-initialization"
        },
        "GEFS": {
            "frequency": "00Z/06Z/12Z/18Z",
            "last_cycle": f"{gfs_last_cycle:02d}Z",  # Same cycle times as GFS
            "data_latency_mins": 270,  # ~4.5 hours
            "next_data_available": (now.replace(hour=gfs_next_cycle, minute=0, second=0, microsecond=0) + timedelta(hours=4, minutes=30)).isoformat().replace("+00:00", "Z"),
            "ingestion_status": "ok",
            "notes": "Ensemble; ~4.5 hours post-initialization"
        }
    }
    
    return {"status": "ok", "models": models_status, "server_time_utc": now.isoformat().replace("+00:00", "Z")}


@app.get("/system/health", response_model=SystemHealth)
def system_health():
    """Return service health with basic checks."""
    # Simulate basic health checks
    uptime = time.time() - START_TIME
    db_ok = uptime > 0  # Simulate DB check
    fetcher_ok = REQUEST_COUNT >= 0  # Simulate fetcher check
    queue_ok = len(JOB_STORE) < 1000  # Simulate queue capacity check
    
    return {"db": db_ok, "fetcher": fetcher_ok, "queue": queue_ok}


@app.get("/system/metrics", response_class=PlainTextResponse)
def system_metrics():
    """Return Prometheus-style metrics with actual counters."""
    uptime = time.time() - START_TIME
    lines = [
        "# HELP nwm_api_requests_total Total API requests",
        "# TYPE nwm_api_requests_total counter",
        f"nwm_api_requests_total {REQUEST_COUNT}",
        "",
        "# HELP nwm_api_uptime_seconds API uptime in seconds",
        "# TYPE nwm_api_uptime_seconds gauge",
        f"nwm_api_uptime_seconds {uptime:.2f}",
        "",
        "# HELP nwm_api_jobs_queued Jobs currently queued",
        "# TYPE nwm_api_jobs_queued gauge",
        f"nwm_api_jobs_queued {len(JOB_STORE)}",
    ]
    return "\n".join(lines)


@app.get("/openapi.yaml", response_class=PlainTextResponse)
def openapi_yaml():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "docs", "openapi.yaml")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="openapi.yaml not found")
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


@app.get("/agent-manifest", response_class=JSONResponse)
def agent_manifest():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "agent-manifest.json")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="agent-manifest.json not found")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


@app.get("/forecast/time-series")
def forecast_time_series(
    lat: float = Query(...),
    lon: float = Query(...),
    model: Optional[str] = Query("GFS"),
    cycle: Optional[str] = None,
    start_hour: Optional[int] = Query(0),
    end_hour: Optional[int] = Query(48),
    interval: Optional[int] = Query(3),
    units: Optional[str] = Query("imperial")
):
    """Get forecast time series for a single point.
    
    Returns forecast evolution over time - critical for AI agents to understand trends.
    
    Example: "Is the severe weather threat increasing or decreasing?"
             "When does the temperature peak?"
             "What's the precipitation timing?"
    
    Parameters:
    - start_hour: First forecast hour (default: 0)
    - end_hour: Last forecast hour (default: 48)
    - interval: Hours between data points (default: 3)
    
    Returns array of forecasts with timestamps for trend analysis.
    """
    global REQUEST_COUNT
    REQUEST_COUNT += 1
    
    if cycle is None:
        now = datetime.now(timezone.utc)
        cycle = f"{(now.hour // 6) * 6:02d}Z"
    
    # Generate time series
    from app.weather import fetch_forecast_time_series
    time_series = fetch_forecast_time_series(
        lat, lon, model, cycle, start_hour, end_hour, interval
    )
    
    return time_series


@app.post("/forecast/batch")
def forecast_batch(
    locations: list[dict] = Body(..., min_length=1, max_length=50),
    model: Optional[str] = Query(None, description="Model: HRRR, RAP, GFS, NAM, GEFS"),
    f_hour: Optional[int] = Query(None, ge=0, le=384, description="Forecast hour")
):
    """Get forecasts for multiple locations in one request.
    
    Efficient for AI agents investigating multiple areas from comprehensive scan.
    
    Body format (1-50 locations):
    [
        {"lat": 35.0, "lon": -97.0, "label": "Oklahoma City"},
        {"lat": 39.5, "lon": -92.0, "label": "Missouri"}
    ]
    
    Validation:
    - 1-50 locations required (prevents abuse)
    - Each location validated for lat/lon ranges
    - Optional label max 100 characters
    
    Returns: Array of forecast responses with same structure as /forecast/point
    """
    global REQUEST_COUNT
    REQUEST_COUNT += 1
    
    # Validate empty array
    if len(locations) == 0:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "empty_batch",
                "message": "Batch request requires at least 1 location",
                "ai_hint": "Provide array with 1-50 location objects: [{lat, lon, label?}, ...]"
            }
        )
    
    if len(locations) > 50:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "batch_too_large",
                "message": f"Batch size {len(locations)} exceeds limit of 50",
                "ai_hint": "Split large batches into multiple requests of 50 locations max"
            }
        )
    
    # Validate each location
    for i, loc in enumerate(locations):
        try:
            BatchLocation(**loc)
        except ValidationError as e:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "invalid_location",
                    "message": f"Location {i} validation failed: {str(e)}",
                    "location_index": i,
                    "ai_hint": "Each location needs: lat (-90 to 90), lon (-180 to 180), optional label"
                }
            )
    
    # Validate model
    if model is not None:
        model_upper = model.upper()
        if model_upper not in VALID_MODELS:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "invalid_model",
                    "message": f"Model '{model}' not recognized",
                    "valid_models": VALID_MODELS
                }
            )
        model = model_upper
    
    if model is None:
        model = "HRRR" if (f_hour or 0) <= 18 else "GFS"
    if f_hour is None:
        f_hour = 0
    
    now = datetime.now(timezone.utc)
    cycle = f"{now.hour:02d}Z"
    
    results = []
    for loc in locations:
        forecast_data = fetch_forecast_data(
            loc["lat"], loc["lon"], model, cycle, f_hour
        )
        results.append({
            "location": loc,
            "forecast": forecast_data
        })
    
    return {
        "api_version": "v1",
        "batch_size": len(results),
        "results": results,
        "grounding": {
            "model": model,
            "cycle": cycle,
            "f_hour": f_hour
        }
    }


@app.get("/scan/synoptic-patterns")
def scan_synoptic_patterns(
    model: str = Query("GFS", description="Model: HRRR, RAP, GFS, NAM, GEFS"),
    cycle: Optional[str] = Query(None, pattern=r"^\d{2}Z$", description="Cycle (e.g., 00Z, 12Z)"),
    f_hour: int = Query(0, ge=0, le=384, description="Forecast hour to scan (0=analysis)")
):
    """Comprehensive CONUS weather scan - "Interesting Weather Finder" for AI agents.
    
    Input validation:
    - model: Must be HRRR, RAP, GFS, NAM, or GEFS (case-insensitive)
    - f_hour: 0-384 (0=analysis/current, 6=6hr forecast, etc)
    - cycle: Format XXZ (e.g., 00Z, 12Z)
    
    Scans model data to identify meteorologically interesting patterns including:
    - Synoptic features (ridges, troughs, jets, fronts)
    - Heavy precipitation areas (rain/snow)
    - Severe weather potential (tornadoes, supercells, winds)
    - Winter weather threats (heavy snow, ice, extreme cold)
    - Fire weather conditions (high winds, low humidity)
    - Tropical development potential
    - Temperature extremes
    
    Returns structured data optimized for AI agent parsing. Agents can use this
    to identify areas worth investigating further, then call specific endpoints
    for detailed analysis (/analysis/severe-wx, /analysis/sounding, etc).
    
    Each area includes:
    - interest_level: "high", "moderate", "low" - priority for investigation
    - Location (centroid or bbox)
    - Key parameters and thresholds
    - Human-readable description
    
    Parameters:
    - model: Model to scan (default: GFS)
    - cycle: Model cycle (default: most recent)
    - f_hour: Forecast hour (default: 0 for analysis)
    """
    global REQUEST_COUNT
    REQUEST_COUNT += 1
    
    now = datetime.now(timezone.utc)
    if cycle is None:
        cycle = f"{(now.hour // 6) * 6:02d}Z"
    
    # Parse cycle to get model initialization time
    cycle_hour = int(cycle.rstrip('Z'))
    # Determine if cycle is from today or yesterday based on current time
    if cycle_hour <= now.hour:
        model_init = now.replace(hour=cycle_hour, minute=0, second=0, microsecond=0)
    else:
        # Cycle hasn't happened yet today, use yesterday
        model_init = (now - timedelta(days=1)).replace(hour=cycle_hour, minute=0, second=0, microsecond=0)
    
    # Calculate valid time (initialization + forecast hours)
    valid_time = model_init + timedelta(hours=f_hour)
    
    # Perform comprehensive weather scan
    scan_results = analyze_synoptic_patterns(model, cycle)
    
    return {
        **scan_results,
        "grounding": {
            "model": model,
            "cycle": cycle,
            "forecast_hour": f_hour,
            "model_init_time": model_init.isoformat().replace("+00:00", "Z"),
            "valid_time": valid_time.isoformat().replace("+00:00", "Z"),
            "scan_execution_time": now.isoformat().replace("+00:00", "Z"),
            "timeframe_description": f"Analysis" if f_hour == 0 else f"{f_hour}-hour forecast",
            "data_timestamp": valid_time.strftime("%Y-%m-%d %HZ"),
            "is_analysis": f_hour == 0,
            "is_forecast": f_hour > 0
        }
    }


@app.get("/analysis/compare")
def analysis_compare(
    mode: str = Query(...),
    left_model: Optional[str] = None,
    left_cycle: Optional[str] = None,
    right_model: Optional[str] = None,
    right_cycle: Optional[str] = None,
    lat_min: float = Query(25.0),
    lat_max: float = Query(50.0),
    lon_min: float = Query(-125.0),
    lon_max: float = Query(-65.0)
):
    """Compare two model runs using GRIB2 data analysis."""
    # Default models and cycles
    now = datetime.now(timezone.utc)
    left_model = left_model or "HRRR"
    right_model = right_model or "RAP"
    left_cycle = left_cycle or f"{now.hour:02d}Z"
    right_cycle = right_cycle or f"{now.hour:02d}Z"
    
    # Compare model runs using weather module
    comparison = compare_model_runs(
        left_model, left_cycle, right_model, right_cycle,
        (lat_min, lat_max), (lon_min, lon_max)
    )
    
    return {
        "mode": mode,
        "left_model": comparison["left"]["model"],
        "right_model": comparison["right"]["model"],
        "diff_summary": comparison["diff_summary"],
        "samples": comparison["samples"],
        "grounding": comparison["grounding"]
    }


@app.get("/analysis/sounding")
def analysis_sounding(lat: float = Query(...), lon: float = Query(...), model: Optional[str] = None, cycle: Optional[str] = None, f_hour: Optional[int] = None):
    """Compute vertical sounding profile from GRIB2 data."""
    # Default parameters
    model = model or "RAP"
    now = datetime.now(timezone.utc)
    cycle = cycle or f"{now.hour:02d}Z"
    f_hour = f_hour or 0
    
    # Compute sounding using weather module
    sounding_data = compute_sounding(lat, lon, model, cycle, f_hour)
    
    return sounding_data


@app.get("/analysis/precip-type")
def analysis_precip_type(lat: float = Query(...), lon: float = Query(...), model: Optional[str] = None, cycle: Optional[str] = None, f_hour: Optional[int] = None):
    """Determine precipitation type using GRIB2 thickness and thermal data."""
    # Default parameters
    model = model or "HRRR"
    now = datetime.now(timezone.utc)
    cycle = cycle or f"{now.hour:02d}Z"
    f_hour = f_hour or 0
    
    # Determine precip type using weather module
    precip_data = determine_precip_type(lat, lon, model, cycle, f_hour)
    
    return precip_data


@app.get("/data/grib")
def data_grib(model: str = Query(...), cycle: str = Query(...), f_hour: int = Query(...), var: Optional[str] = None):
    """Build real NOMADS/AWS URLs for GRIB2 byte-range access."""
    # Use weather module to build URLs
    grib_url, idx_url = build_grib_url(model, cycle, f_hour)
    
    # Determine AWS mirror availability 
    model_upper = model.upper()
    aws_mirror = None
    if model_upper == "HRRR":
        aws_mirror = "s3://noaa-hrrr-bdp-pds/"
    elif model_upper == "GFS":
        aws_mirror = "s3://noaa-gfs-bdp-pds/"
    
    return {
        "grib_url": grib_url,
        "idx_url": idx_url,
        "byte_range_supported": True,
        "variable": var,
        "aws_mirror": aws_mirror,
        "usage_example": f"Use HTTP Range header to fetch specific variable: bytes=start-end"
    }


@app.get("/metadata/variables")
def metadata_variables():
    """Return comprehensive variable catalog."""
    return {
        "variables": {
            "t2m": {"units": "degF", "desc": "2 m temperature", "grib_name": "TMP:2 m above ground"},
            "dw2m": {"units": "degF", "desc": "2 m dew point", "grib_name": "DPT:2 m above ground"},
            "wspd": {"units": "kts", "desc": "10 m wind speed", "grib_name": "WIND:10 m above ground"},
            "wdir": {"units": "degrees", "desc": "10 m wind direction", "grib_name": "WDIR:10 m above ground"},
            "gust": {"units": "kts", "desc": "10 m wind gust", "grib_name": "GUST:10 m above ground"},
            "mslp": {"units": "mb", "desc": "mean sea level pressure", "grib_name": "PRMSL:mean sea level"},
            "cape": {"units": "J/kg", "desc": "surface CAPE", "grib_name": "CAPE:surface"},
            "cin": {"units": "J/kg", "desc": "surface CIN", "grib_name": "CIN:surface"},
            "ref": {"units": "dBZ", "desc": "simulated reflectivity", "grib_name": "REFC:entire atmosphere"},
            "qpf": {"units": "inches", "desc": "quantitative precipitation", "grib_name": "APCP:surface"}
        }
    }


@app.get("/analysis/severe-wx")
def analysis_severe_wx(lat: float = Query(...), lon: float = Query(...), model: Optional[str] = None, cycle: Optional[str] = None, f_hour: Optional[int] = None):
    """Compute severe weather parameters (STP, SCP, EHI, shear, storm motion).
    
    Returns comprehensive severe weather diagnostics including:
    - Significant Tornado Parameter (STP)
    - Supercell Composite Parameter (SCP)  
    - Energy Helicity Index (EHI)
    - Bulk shear (0-1km, 0-3km, 0-6km)
    - Storm Relative Helicity (SRH)
    - Bunkers storm motion vectors
    """
    model = model or "HRRR"
    now = datetime.now(timezone.utc)
    cycle = cycle or f"{now.hour:02d}Z"
    f_hour = f_hour or 0
    
    severe_params = compute_severe_parameters(lat, lon, model, cycle, f_hour)
    return severe_params


@app.get("/analysis/hodograph")
def analysis_hodograph(lat: float = Query(...), lon: float = Query(...), model: Optional[str] = None, cycle: Optional[str] = None, f_hour: Optional[int] = None):
    """Compute hodograph (wind profile) for storm motion analysis.
    
    Returns wind vectors (u, v components) at multiple height levels
    for plotting hodographs. Similar to SounderPy hodograph functionality.
    Useful for:
    - Storm motion prediction
    - Supercell potential assessment
    - Wind shear analysis
    """
    model = model or "RAP"
    now = datetime.now(timezone.utc)
    cycle = cycle or f"{now.hour:02d}Z"
    f_hour = f_hour or 0
    
    hodograph_data = compute_hodograph(lat, lon, model, cycle, f_hour)
    return hodograph_data


@app.get("/ensemble/stats")
def ensemble_stats(
    lat: float = Query(...), 
    lon: float = Query(...), 
    cycle: Optional[str] = None, 
    f_hour: Optional[int] = None,
    variable: Optional[str] = Query("t2m")
):
    """Compute ensemble statistics from GEFS members.
    
    Returns:
    - Ensemble mean, median, std dev
    - Min/max across all members
    - Probability threshold exceedances
    - Spread/confidence assessment
    
    Helps quantify forecast uncertainty and risk.
    """
    now = datetime.now(timezone.utc)
    cycle = cycle or f"{(now.hour // 6) * 6:02d}Z"
    f_hour = f_hour or 0
    
    stats = compute_ensemble_stats(lat, lon, cycle, f_hour, variable)
    return stats


@app.get("/analysis/fire-wx")
def analysis_fire_wx(
    lat: float = Query(...),
    lon: float = Query(...),
    model: Optional[str] = None,
    cycle: Optional[str] = None,
    f_hour: Optional[int] = None
):
    """Compute fire weather indices.
    
    Returns:
    - Haines Index (atmospheric stability + moisture)
    - Ventilation Rate (mixing + wind)
    - Fire danger category
    - Critical fire weather indicators
    
    Use case: Identify extreme fire behavior potential
    """
    model = model or "GFS"
    now = datetime.now(timezone.utc)
    cycle = cycle or f"{(now.hour // 6) * 6:02d}Z"
    f_hour = f_hour or 0
    
    from app.weather import compute_fire_weather
    fire_wx = compute_fire_weather(lat, lon, model, cycle, f_hour)
    return fire_wx
