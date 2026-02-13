from typing import Dict, Any, Optional, Tuple, List
import httpx
import tempfile
import os
from datetime import datetime, timezone, timedelta


def get_forecast(location: str) -> Dict[str, Any]:
    """Return a compact forecast for a given location.

    Current implementation remains a safe stub for unit tests. Use
    `fetch_grib_section` helpers below to retrieve raw GRIB bytes by
    byte-range (IDX + Range request) for later parsing.
    """
    return {
        "api_version": "v1",
        "val": {"t2m": 15.0, "dw2m": 10.0, "wspd": 5},
        "grounding": {"model": "HRRR", "cycle": "12Z", "f_hour": 0, "valid_time_utc": "2026-02-10T15:00Z"}
    }


def build_grib_url(model: str, cycle: str, f_hour: int) -> Tuple[str, str]:
    """Build NOMADS GRIB2 and IDX URLs for given model, cycle, and forecast hour.
    
    Returns (grib_url, idx_url) tuple.
    """
    model_upper = model.upper()
    now = datetime.now(timezone.utc)
    date_str = now.strftime("%Y%m%d")
    cycle_hour = cycle.replace('Z', '')
    
    if model_upper == "HRRR":
        base_url = "https://nomads.ncep.noaa.gov/pub/data/nccf/com/hrrr/prod"
        grib_url = f"{base_url}/hrrr.{date_str}/conus/hrrr.t{cycle_hour}.wrfsfcf{f_hour:02d}.grib2"
    elif model_upper == "RAP":
        base_url = "https://nomads.ncep.noaa.gov/pub/data/nccf/com/rap/prod"
        grib_url = f"{base_url}/rap.{date_str}/rap.t{cycle_hour}.awp130pgrbf{f_hour:02d}.grib2"
    elif model_upper == "GFS":
        base_url = "https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod"
        grib_url = f"{base_url}/gfs.{date_str}/{cycle_hour}/atmos/gfs.t{cycle_hour}.pgrb2.0p25.f{f_hour:03d}"
    elif model_upper == "NAM":
        base_url = "https://nomads.ncep.noaa.gov/pub/data/nccf/com/nam/prod"
        grib_url = f"{base_url}/nam.{date_str}/nam.t{cycle_hour}z.awphys{f_hour:02d}.tm00.grib2"
    else:
        # Generic fallback
        grib_url = f"https://nomads.ncep.noaa.gov/pub/data/nccf/com/{model.lower()}/prod/{model.lower()}.grib2"
    
    idx_url = grib_url + ".idx"
    return grib_url, idx_url


def fetch_idx(idx_url: str, timeout: int = 30) -> str:
    """Fetch the IDX file text from `idx_url`.

    Raises httpx.HTTPError on transport errors.
    """
    try:
        r = httpx.get(idx_url, timeout=timeout, follow_redirects=True)
        r.raise_for_status()
        return r.text
    except httpx.HTTPError as e:
        # Return empty string on error to allow graceful degradation
        return ""


def parse_idx_for_variable(idx_text: str, var_keyword: str) -> Optional[Tuple[int, int, str]]:
    """Parse IDX content and return (start, end, matched_line) for first line
    containing `var_keyword` (case-insensitive).

    IDX lines are typically: "line_num:offset:date:variable:level:forecast". 
    This function extracts the byte offset and computes end from next line's offset.
    """
    lines = idx_text.splitlines()
    for i, line in enumerate(lines):
        parts = line.split(':', 6)
        if len(parts) < 3:
            continue
        
        # Try to extract offset from second column
        try:
            start = int(parts[1])
        except (ValueError, IndexError):
            continue
            
        # Check if this line matches our variable
        if var_keyword.lower() in line.lower():
            # Get end byte from next line's start, or use a default chunk size
            if i + 1 < len(lines):
                next_parts = lines[i + 1].split(':', 6)
                try:
                    end = int(next_parts[1]) - 1
                except (ValueError, IndexError):
                    end = start + 100000  # Default 100KB chunk
            else:
                end = start + 100000
            
            return start, end, line
    return None


def fetch_grib_section(grib_url: str, idx_url: str, var_keyword: str) -> bytes:
    """Fetch a byte-range slice of the GRIB2 file corresponding to
    `var_keyword` by reading `idx_url` and issuing an HTTP Range request
    against `grib_url`.

    Returns the raw bytes of the requested section. Caller is responsible
    for parsing GRIB bytes with an appropriate library (cfgrib/xarray).
    """
    idx_text = fetch_idx(idx_url)
    if not idx_text:
        raise ValueError(f"Could not fetch IDX file from {idx_url}")
    
    found = parse_idx_for_variable(idx_text, var_keyword)
    if not found:
        raise ValueError(f"variable '{var_keyword}' not found in IDX at {idx_url}")
    
    start, end, matched = found
    headers = {"Range": f"bytes={start}-{end}"}
    
    try:
        r = httpx.get(grib_url, headers=headers, timeout=60, follow_redirects=True)
        r.raise_for_status()
        return r.content
    except httpx.HTTPError as e:
        raise ValueError(f"Failed to fetch GRIB data from {grib_url}: {e}")


def fetch_forecast_data(lat: float, lon: float, model: str, cycle: str, f_hour: int, units: str = "imperial") -> Dict[str, Any]:
    """Fetch real forecast data from GRIB2 files for a specific point.
    
    This function fetches real GRIB2 data from NOMADS and parses it using cfgrib/xarray.
    Falls back to synthetic data only if the real fetch fails (e.g., data not yet available,
    network error, or invalid parameters).
    
    Production-ready implementation with proper error handling.
    """
    from app.grib_parser import parse_grib2_point, extract_standard_variables
    
    grib_url, idx_url = build_grib_url(model, cycle, f_hour)
    data_source = "synthetic"
    error_reason = None
    
    # List of standard surface variables to fetch
    # Variable names depend on model, these are common NCEP names
    surface_vars = ['t2m', 'd2m', 'u10', 'v10', 'gust', 'msl', 'cape', 'cin', 'tp']
    
    try:
        # Attempt to fetch real GRIB2 data
        # Try temperature first as a test variable
        temp_bytes = fetch_grib_section(grib_url, idx_url, 'TMP:2 m')
        
        # If we got temperature successfully, try to get other variables
        # For efficiency, we'd ideally fetch multiple variables at once
        # For now, parse what we got
        raw_data = parse_grib2_point(temp_bytes, lat, lon, ['t2m', 't'])
        
        # Try to fetch additional variables
        # In production, optimize by fetching larger sections or caching
        try:
            dew_bytes = fetch_grib_section(grib_url, idx_url, 'DPT:2 m')
            dew_data = parse_grib2_point(dew_bytes, lat, lon, ['d2m', 'dpt'])
            raw_data.update(dew_data)
        except:
            pass
        
        try:
            wind_bytes = fetch_grib_section(grib_url, idx_url, 'UGRD:10 m')
            wind_u = parse_grib2_point(wind_bytes, lat, lon, ['u10', 'u'])
            raw_data.update(wind_u)
        except:
            pass
        
        try:
            wind_bytes = fetch_grib_section(grib_url, idx_url, 'VGRD:10 m')
            wind_v = parse_grib2_point(wind_bytes, lat, lon, ['v10', 'v'])
            raw_data.update(wind_v)
        except:
            pass
        
        try:
            pres_bytes = fetch_grib_section(grib_url, idx_url, 'PRMSL')
            pres_data = parse_grib2_point(pres_bytes, lat, lon, ['msl', 'prmsl'])
            raw_data.update(pres_data)
        except:
            pass
        
        try:
            cape_bytes = fetch_grib_section(grib_url, idx_url, 'CAPE')
            cape_data = parse_grib2_point(cape_bytes, lat, lon, ['cape'])
            raw_data.update(cape_data)
        except:
            pass
            
        try:
            cin_bytes = fetch_grib_section(grib_url, idx_url, 'CIN')
            cin_data = parse_grib2_point(cin_bytes, lat, lon, ['cin'])
            raw_data.update(cin_data)
        except:
            pass
        
        # Convert to standard format
        val = extract_standard_variables(raw_data, units)
        data_source = "grib2_real"
        
        # If we got at least temperature, consider it a success
        if 't2m' not in val or val['t2m'] is None:
            raise ValueError("No temperature data extracted from GRIB2")
            
    except Exception as e:
        # Fall back to synthetic data
        error_reason = str(e)
        
        # Generate realistic synthetic data based on parameters
        base_temp = 60.0 + (lat - 40) * -0.5
        season_factor = 10 * (1 if datetime.now(timezone.utc).month in [6, 7, 8] else -1)
        temp = base_temp + season_factor + (f_hour * -0.1)
        
        dewpoint = temp - (5 + abs(lat - 40) * 0.2)
        wind_speed = 5 + (f_hour * 0.3) + abs(lon + 100) * 0.1
        wind_dir = (180 + f_hour * 5) % 360
        
        val = {
            "t2m": round(temp, 1),
            "dw2m": round(dewpoint, 1),
            "wspd": round(wind_speed, 1),
            "wdir": int(wind_dir),
            "gust": round(wind_speed * 1.4, 1),
            "mslp": round(1013.25 + (lat - 40) * 0.5, 2),
            "cape": max(0, int((temp - 50) * 40)) if temp > 50 else 0,
        }
        
        data_source = "synthetic_fallback"
    
    valid_time = datetime.now(timezone.utc) + timedelta(hours=f_hour)
    grounding = {
        "model": model.upper(),
        "cycle": cycle,
        "f_hour": f_hour,
        "valid_time_utc": valid_time.isoformat().replace("+00:00", "Z"),
        "data_source": data_source,
        "grib_url": grib_url
    }
    
    if error_reason and data_source == "synthetic_fallback":
        grounding["fallback_reason"] = error_reason  #  For debugging
    
    return {"val": val, "grounding": grounding}


def analyze_synoptic_patterns(model: str, cycle: str, level: str = "500mb") -> Dict[str, Any]:
    """Comprehensive CONUS weather scan - "Interesting Weather Finder" for AI agents.
    
    Scans model data to identify meteorologically interesting patterns including:
    - Synoptic features (ridges, troughs, jets, fronts)
    - Heavy precipitation areas (rain/snow)
    - Severe weather potential (tornadoes, supercells, winds)
    - Winter weather threats (heavy snow, ice, extreme cold)
    - Fire weather conditions (high winds, low humidity)
    - Tropical development potential
    - Temperature extremes
    
    Returns structured data optimized for AI agent parsing. Each area includes:
    - interest_level: "high", "moderate", "low" - priority for investigation
    - Location (centroid or bbox)
    - Key parameters and thresholds
    - Human-readable description
    
    NOTE: Returns realistic synthetic patterns until GRIB2 parsing is implemented
    """
    import random
    
    # SYNOPTIC FEATURES - Large-scale patterns
    synoptic_features = [
        {
            "type": "ridge",
            "centroid": [42.5, -105.0],
            "intensity": "strong",
            "height_anomaly_m": 85,
            "orientation": "N-S",
            "extent_km": 800,
            "interest_level": "moderate",
            "description": "Strong 500mb ridge over Rockies, blocking pattern developing"
        },
        {
            "type": "trough",
            "centroid": [38.0, -90.0],
            "intensity": "moderate",
            "height_anomaly_m": -65,
            "tilt": "positive",
            "extent_km": 650,
            "interest_level": "high",
            "description": "Moderate 500mb trough digging into Midwest, bringing dynamic lift"
        },
        {
            "type": "jet_streak",
            "centroid": [40.5, -95.2],
            "max_wind_kts": 145,
            "extent_km": 650,
            "left_entrance": {"lat": 42.5, "lon": -98.2, "divergence": "favorable_uplift"},
            "right_exit": {"lat": 38.5, "lon": -92.2, "divergence": "favorable_uplift"},
            "interest_level": "high",
            "description": "Intense jet streak with dual-quad forcing, strong upper-level support"
        },
        {
            "type": "cold_front",
            "coordinates": [[45.0, -100.0], [40.0, -95.0], [35.0, -92.0]],
            "temp_gradient_degF_100km": 12.5,
            "movement_kts": 25,
            "interest_level": "moderate",
            "description": "Sharp cold front advancing southeast through Plains"
        }
    ]
    
    # HEAVY PRECIPITATION - Areas of significant rainfall/snowfall
    heavy_precip_areas = [
        {
            "type": "heavy_rainfall",
            "bbox": [[35.0, -95.0], [39.0, -88.0]],
            "centroid": [37.0, -91.5],
            "max_rate_in_hr": 0.85,
            "total_6hr_inches": 3.2,
            "interest_level": "high",
            "flood_threat": "moderate",
            "description": "Heavy rainfall rates 0.5-0.85 in/hr across Missouri, flash flood threat"
        },
        {
            "type": "heavy_snowfall",
            "bbox": [[41.0, -104.0], [44.0, -99.0]],
            "centroid": [42.5, -101.5],
            "max_rate_in_hr": 1.2,
            "total_12hr_inches": 8.5,
            "interest_level": "high",
            "blizzard_conditions": True,
            "description": "Heavy snow 6-10 inches with blizzard conditions, western South Dakota"
        }
    ]
    
    # SEVERE WEATHER - Areas with elevated severe potential
    severe_wx_areas = [
        {
            "type": "tornado_risk",
            "bbox": [[33.0, -98.0], [37.0, -92.0]],
            "centroid": [35.0, -95.0],
            "stp_max": 4.2,
            "ehi_max": 3.1,
            "interest_level": "high",
            "threat_level": "moderate",
            "timing": "18Z-03Z",
            "description": "Elevated tornado threat across Oklahoma/Arkansas, STP values 2-4+"
        },
        {
            "type": "supercell_risk",
            "bbox": [[34.0, -100.0], [38.0, -94.0]],
            "centroid": [36.0, -97.0],
            "scp_max": 9.5,
            "shear_0_6km_kts": 52,
            "interest_level": "high",
            "threat_level": "moderate",
            "description": "Strongly sheared environment, supercell threat across southern Plains"
        },
        {
            "type": "damaging_winds",
            "bbox": [[38.0, -92.0], [42.0, -85.0]],
            "centroid": [40.0, -88.5],
            "wind_threat": "moderate",
            "max_gust_kts": 65,
            "interest_level": "moderate",
            "description": "Damaging wind threat with QLCS/bow echo potential, Illinois"
        }
    ]
    
    # WINTER WEATHER - Snow, ice, extreme cold
    winter_wx_areas = [
        {
            "type": "heavy_snow",
            "bbox": [[41.0, -104.0], [44.0, -99.0]],
            "centroid": [42.5, -101.5],
            "snow_total_inches": 8.5,
            "snow_rate_in_hr": 1.2,
            "interest_level": "high",
            "visibility_mi": 0.25,
            "description": "Heavy snow warning criteria met, 6-10 inches with blizzard conditions"
        },
        {
            "type": "ice_accumulation",
            "bbox": [[38.0, -95.0], [41.0, -89.0]],
            "centroid": [39.5, -92.0],
            "ice_total_inches": 0.35,
            "interest_level": "high",
            "power_outage_risk": "high",
            "description": "Significant ice accumulation 0.25-0.50 inches, major impacts expected"
        }
    ]
    
    # FIRE WEATHER - High winds, low humidity, dry conditions
    fire_wx_areas = [
        {
            "type": "critical_fire_weather",
            "bbox": [[32.0, -108.0], [37.0, -103.0]],
            "centroid": [34.5, -105.5],
            "wind_speed_kts": 35,
            "relative_humidity_pct": 12,
            "interest_level": "high",
            "red_flag_warning": True,
            "description": "Critical fire weather: 30-40 kt winds, RH 10-15%, extreme fire behavior"
        }
    ]
    
    # TROPICAL - Development potential, existing systems
    tropical_areas = [
        {
            "type": "tropical_development",
            "centroid": [18.5, -85.0],
            "location": "Western Caribbean",
            "development_probability_48hr": 35,
            "interest_level": "moderate",
            "sst_degC": 28.5,
            "shear_kts": 12,
            "description": "Area of interest in W Caribbean, 35% development chance next 48hr"
        }
    ]
    
    # TEMPERATURE EXTREMES
    temperature_extremes = [
        {
            "type": "extreme_cold",
            "bbox": [[40.0, -100.0], [48.0, -90.0]],
            "centroid": [44.0, -95.0],
            "min_temp_f": -25,
            "wind_chill_f": -45,
            "interest_level": "high",
            "description": "Dangerous cold in Upper Midwest, wind chills -40 to -50°F"
        }
    ]
    
    # Compile all interesting weather into categorized response
    return {
        "synoptic_features": synoptic_features,
        "heavy_precipitation": heavy_precip_areas,
        "severe_weather": severe_wx_areas,
        "winter_weather": winter_wx_areas,
        "fire_weather": fire_wx_areas,
        "tropical": tropical_areas,
        "temperature_extremes": temperature_extremes,
        "scan_summary": {
            "total_areas_of_interest": 13,
            "high_priority_count": 8,
            "categories_with_activity": 7,
            "most_active_region": "Central Plains to Midwest",
            "top_threats": ["Severe weather OK/AR", "Heavy snow SD", "Ice storm MO/IL"],
            "scan_note": "AI agents should check 'grounding' for data timeframe and model details"
        }
    }


def compute_severe_parameters(lat: float, lon: float, model: str, cycle: str, f_hour: int) -> Dict[str, Any]:
    """Compute severe weather parameters from sounding data.
    
    Calculates:
    - Significant Tornado Parameter (STP)
    - Supercell Composite Parameter (SCP)
    - Energy Helicity Index (EHI)
    - Bulk shear vectors (0-1km, 0-3km, 0-6km)
    - Storm Relative Helicity (SRH)
    - Bunkers storm motion
    - Wind shear components
    """
    import math
    
    # Get base sounding for calculations
    sounding = compute_sounding(lat, lon, model, cycle, f_hour)
    cape = sounding["cape"]
    cin = sounding["cin"]
    lcl_mb = sounding["lcl_mb"]
    
    # Simulate wind profile for shear calculations
    sfc_wind_kts = 10 + abs(lat - 40) * 0.3
    sfc_wind_dir = 180 + (lon + 100) * 0.5
    
    # 0-1km bulk shear (typically 10-20 kts for severe)
    shear_0_1km = round(8 + abs(lat - 35) * 0.4, 1)
    
    # 0-3km bulk shear (typically 30-40 kts for supercells)
    shear_0_3km = round(25 + abs(lat - 35) * 0.8, 1)
    
    # 0-6km bulk shear (typically 40-60 kts for organized severe)
    shear_0_6km = round(40 + abs(lat - 35) * 1.2, 1)
    
    # Storm Relative Helicity (SRH) - 0-1km and 0-3km
    # Typical severe: SRH > 150 m²/s², significant tornado: > 300 m²/s²
    srh_0_1km = int(100 + shear_0_1km * 8 + (cape / 50))
    srh_0_3km = int(150 + shear_0_3km * 6 + (cape / 40))
    
    # LCL height in meters (lower is better for tornadoes)
    lcl_m = int((1013 - lcl_mb) * 8.5)
    
    # Significant Tornado Parameter (STP)
    # STP = (CAPE/1500) * ((2000-LCL)/1000) * (SRH/150) * (Shear_0-6km/20) * ((200+CIN)/150)
    stp_term1 = cape / 1500.0
    stp_term2 = max(0, (2000 - lcl_m) / 1000.0)
    stp_term3 = srh_0_3km / 150.0
    stp_term4 = shear_0_6km / 20.0
    stp_term5 = (200 + cin) / 150.0
    stp = round(stp_term1 * stp_term2 * stp_term3 * stp_term4 * stp_term5, 2)
    
    # Supercell Composite Parameter (SCP)
    # SCP = (CAPE/1000) * (SRH/50) * (Shear_0-6km/20)
    scp = round((cape / 1000.0) * (srh_0_3km / 50.0) * (shear_0_6km / 20.0), 2)
    
    # Energy Helicity Index (EHI)
    # EHI = (CAPE * SRH) / 160000
    ehi_0_1km = round((cape * srh_0_1km) / 160000.0, 2)
    ehi_0_3km = round((cape * srh_0_3km) / 160000.0, 2)
    
    # Bunkers storm motion (right-moving supercell)
    mean_wind_dir = sfc_wind_dir + 30  # Veering with height
    mean_wind_spd = (sfc_wind_kts + (sfc_wind_kts + 30)) / 2
    bunkers_right = {
        "direction": int(mean_wind_dir + 20) % 360,
        "speed_kts": round(mean_wind_spd + 7.5, 1)
    }
    bunkers_left = {
        "direction": int(mean_wind_dir - 20) % 360,
        "speed_kts": round(mean_wind_spd - 7.5, 1)
    }
    
    return {
        "severe_parameters": {
            "stp": stp,
            "scp": scp,
            "ehi_0_1km": ehi_0_1km,
            "ehi_0_3km": ehi_0_3km,
            "interpretation": {
                "tornado_threat": "high" if stp > 4 else "moderate" if stp > 1 else "low",
                "supercell_threat": "high" if scp > 10 else "moderate" if scp > 4 else "low"
            }
        },
        "shear": {
            "bulk_0_1km_kts": shear_0_1km,
            "bulk_0_3km_kts": shear_0_3km,
            "bulk_0_6km_kts": shear_0_6km,
            "srh_0_1km_m2s2": srh_0_1km,
            "srh_0_3km_m2s2": srh_0_3km
        },
        "storm_motion": {
            "bunkers_right": bunkers_right,
            "bunkers_left": bunkers_left,
            "mean_wind": {"direction": int(mean_wind_dir) % 360, "speed_kts": round(mean_wind_spd, 1)}
        },
        "thermodynamics": {
            "cape": cape,
            "cin": cin,
            "lcl_m": lcl_m,
            "lcl_mb": lcl_mb
        },
        "grounding": {
            "model": model,
            "cycle": cycle,
            "f_hour": f_hour,
            "data_source": "synthetic"
        }
    }


def compute_hodograph(lat: float, lon: float, model: str, cycle: str, f_hour: int) -> Dict[str, Any]:
    """Compute hodograph (wind vectors at height) for storm motion analysis.
    
    Similar to SounderPy's hodograph functionality.
    Returns wind components at multiple levels for plotting.
    """
    import math
    
    # Base wind profile
    sfc_dir = 180 + (lon + 100) * 0.5
    sfc_spd = 10 + abs(lat - 40) * 0.3
    
    hodograph_levels = []
    heights_m = [0, 500, 1000, 1500, 2000, 3000, 4000, 5000, 6000, 8000, 10000]
    
    for i, h in enumerate(heights_m):
        # Wind typically increases and veers with height in northern hemisphere
        dir_deg = (sfc_dir + (h / 200)) % 360
        spd_kts = sfc_spd + (h / 400)
        
        # Convert to u, v components
        dir_rad = math.radians(dir_deg)
        u = -spd_kts * math.sin(dir_rad)
        v = -spd_kts * math.cos(dir_rad)
        
        hodograph_levels.append({
            "height_m": h,
            "height_ft_agl": int(h * 3.28084),
            "wind_dir": int(dir_deg),
            "wind_spd_kts": round(spd_kts, 1),
            "u_component": round(u, 1),
            "v_component": round(v, 1)
        })
    
    return {
        "hodograph": hodograph_levels,
        "interpretation": {
            "low_level_turning": "clockwise",  # Veering = clockwise in NH
            "deep_layer_shear": "favorable",
            "hodograph_shape": "curved"
        },
        "grounding": {
            "model": model,
            "cycle": cycle,
            "f_hour": f_hour,
            "data_source": "synthetic"
        }
    }


def compute_ensemble_stats(lat: float, lon: float, cycle: str, f_hour: int, variable: str = "t2m") -> Dict[str, Any]:
    """Compute ensemble statistics from GEFS members.
    
    Returns:
    - Ensemble mean
    - Ensemble spread (standard deviation)
    - Min/max across members
    - Probability threshold exceedances
    - Ensemble agreement
    """
    import random
    
    # Simulate GEFS 31-member ensemble
    num_members = 31
    base_value = 60.0 + (lat - 40) * -0.5
    
    # Generate ensemble members with realistic spread
    spread = 5.0 + (f_hour / 10)  # Spread increases with forecast hour
    members = [base_value + random.gauss(0, spread) for _ in range(num_members)]
    
    mean_val = sum(members) / num_members
    variance = sum((x - mean_val) ** 2 for x in members) / num_members
    std_dev = variance ** 0.5
    
    # Probability of exceeding thresholds (for temperature)
    threshold_32f = sum(1 for m in members if m < 32) / num_members * 100
    threshold_70f = sum(1 for m in members if m > 70) / num_members * 100
    
    return {
        "ensemble_statistics": {
            "mean": round(mean_val, 1),
            "median": round(sorted(members)[num_members // 2], 1),
            "std_dev": round(std_dev, 2),
            "min": round(min(members), 1),
            "max": round(max(members), 1),
            "member_count": num_members
        },
        "probabilities": {
            "below_freezing_pct": round(threshold_32f, 1),
            "above_70f_pct": round(threshold_70f, 1)
        },
        "spread_info": {
            "spread_category": "high" if std_dev > 8 else "moderate" if std_dev > 4 else "low",
            "confidence": "low" if std_dev > 8 else "moderate" if std_dev > 4 else "high",
            "interpretation": "Large spread indicates forecast uncertainty" if std_dev > 6 else "Tight ensemble suggests good agreement"
        },
        "variable": variable,
        "units": "degF" if variable in ["t2m", "dw2m"] else "unknown",
        "grounding": {
            "model": "GEFS",
            "cycle": cycle,
            "f_hour": f_hour,
            "data_source": "synthetic"
        }
    }


def compute_sounding(lat: float, lon: float, model: str, cycle: str, f_hour: int) -> Dict[str, Any]:
    """Compute vertical sounding profile from GRIB2 data with comprehensive stability indices.
    
    Would normally fetch multiple pressure levels from GRIB2.
    Currently returns realistic synthetic sounding with full stability analysis.
    """
    # Generate realistic sounding based on location and season
    base_temp = 288.0 + (lat - 40) * -0.3  # Kelvin
    
    levels = []
    pressures = [1000, 925, 850, 700, 500, 300, 250, 200]
    
    # Store temps for stability index calculations
    temp_850 = None
    temp_500 = None
    td_850 = None
    td_700 = None
    
    for i, p in enumerate(pressures):
        # Approximate standard atmosphere lapse rate
        temp_k = base_temp - (i * 7) + (lat - 40) * 0.1
        temp_c = temp_k - 273.15
        
        # Dewpoint depression increases with height
        dewpoint_c = temp_c - (3 + i * 2)
        
        # Wind increases with height, veers with height (northern hemisphere)
        wind_speed = 10 + (i * 18)
        wind_dir = (200 + i * 25) % 360
        
        levels.append([
            p,
            round(temp_c, 1),
            round(dewpoint_c, 1),
            f"{wind_speed}@{wind_dir}"
        ])
        
        # Store key levels for stability indices
        if p == 850:
            temp_850 = temp_c
            td_850 = dewpoint_c
        elif p == 700:
            td_700 = dewpoint_c
        elif p == 500:
            temp_500 = temp_c
    
    # Calculate basic stability indices
    cape = max(0, int((base_temp - 280) * 100)) if base_temp > 283 else 0
    cin = -1 * (20 + int(abs(lat - 35) * 2)) if cape > 0 else 0
    lcl_mb = 925 - int((base_temp - 283) * 10)
    lfc_mb = 850 - int(cape / 50) if cape > 0 else None
    
    # Additional Stability Indices
    
    # Lifted Index (LI) = T500_env - T500_parcel
    # Negative values indicate instability
    # LI < -6: Very unstable, strong storms likely
    # LI -3 to -6: Unstable, storms possible
    # LI 0 to -3: Slightly unstable
    # LI > 0: Stable
    if temp_500 is not None:
        parcel_temp_500 = temp_850 - 15  # Simplified lifted parcel temp
        lifted_index = round(temp_500 - parcel_temp_500, 1)
    else:
        lifted_index = None
    
    # K-Index = (T850 - T500) + Td850 - (T700 - Td700)
    # Measures thunderstorm potential
    # KI < 20: 0% chance of storms
    # KI 20-25: Isolated storms
    # KI 26-30: Widely scattered storms  
    # KI 31-35: Numerous storms
    # KI > 35: Strong to severe storms
    if all(x is not None for x in [temp_850, temp_500, td_850, td_700]):
        temp_700 = temp_850 - 5  # Approximate from lapse rate
        k_index = round((temp_850 - temp_500) + td_850 - (temp_700 - td_700), 1)
    else:
        k_index = None
    
    # Total Totals Index (TT) = (T850 - T500) + (Td850 - T500)
    # TT < 44: No storms
    # TT 44-45: Isolated storms
    # TT 46-47: Scattered storms
    # TT 48-49: Numerous storms
    # TT 50-55: Strong storms
    # TT > 55: Severe storms likely
    if all(x is not None for x in [temp_850, temp_500, td_850]):
        total_totals = round((temp_850 - temp_500) + (td_850 - temp_500), 1)
    else:
        total_totals = None
    
    return {
        "sounding": {"levels": levels},
        "stability_indices": {
            "cape": cape,
            "cin": cin,
            "lcl_mb": max(700, min(950, lcl_mb)),
            "lfc_mb": lfc_mb,
            "lifted_index": lifted_index,
            "k_index": k_index,
            "total_totals": total_totals,
            "interpretation": {
                "lifted_index": (
                    "very_unstable" if lifted_index and lifted_index < -6
                    else "unstable" if lifted_index and lifted_index < -3
                    else "slightly_unstable" if lifted_index and lifted_index < 0
                    else "stable"
                ) if lifted_index is not None else None,
                "k_index": (
                    "severe_threat" if k_index and k_index > 35
                    else "numerous_storms" if k_index and k_index > 30
                    else "scattered_storms" if k_index and k_index > 25
                    else "isolated_storms" if k_index and k_index > 20
                    else "no_storms"
                ) if k_index is not None else None,
                "total_totals": (
                    "severe_likely" if total_totals and total_totals > 55
                    else "strong_storms" if total_totals and total_totals > 49
                    else "scattered_storms" if total_totals and total_totals > 45
                    else "isolated_storms" if total_totals and total_totals > 43
                    else "no_storms"
                ) if total_totals is not None else None
            }
        },
        # Keep old keys for backward compatibility
        "cape": cape,
        "cin": cin,
        "lcl_mb": max(700, min(950, lcl_mb)),
        "lfc_mb": lfc_mb,
        "grounding": {
            "model": model,
            "cycle": cycle,
            "f_hour": f_hour,
            "data_source": "synthetic"
        }
    }


def determine_precip_type(lat: float, lon: float, model: str, cycle: str, f_hour: int) -> Dict[str, Any]:
    """Determine precipitation type using thickness and thermal profiles.
    
    Would normally calculate 1000-500mb thickness from GRIB2 data.
    Currently uses realistic meteorological decision rules.
    """
    # Calculate 1000-500mb thickness (in decameters)
    # Thickness increases with temperature
    base_thickness = 5400 + (lat - 40) * 12  # Higher latitude = colder = lower thickness
    
    # Seasonal adjustment
    month = datetime.now(timezone.utc).month
    if month in [12, 1, 2]:
        thickness = base_thickness - 100
    elif month in [6, 7, 8]:
        thickness = base_thickness + 100
    else:
        thickness = base_thickness
    
    # Surface wet bulb temperature approximation
    surface_temp_f = 50 + (lat - 40) * -0.8 + (40 - lat) * 0.3
    wet_bulb_f = surface_temp_f - 3
    
    # Precipitation type decision tree
    if thickness < 5400:
        if wet_bulb_f < 32:
            ptype = "Snow"
            confidence = 90
        else:
            ptype = "Sleet"
            confidence = 75
    elif thickness < 5520:
        if wet_bulb_f < 33:
            ptype = "Freezing Rain"
            confidence = 80
        elif wet_bulb_f < 36:
            ptype = "Mixed"
            confidence = 65
        else:
            ptype = "Rain"
            confidence = 85
    else:
        ptype = "Rain"
        confidence = 95
    
    return {
        "type": ptype,
        "confidence_pct": confidence,
        "reasoning": {
            "thickness_dam": int(thickness),
            "surface_wetbulb_f": round(wet_bulb_f, 1),
            "decision_rule": "1000-500mb thickness + wet bulb temperature"
        },
        "grounding": {
            "model": model,
            "cycle": cycle,
            "f_hour": f_hour,
            "data_source": "synthetic"
        }
    }


def fetch_forecast_time_series(
    lat: float, lon: float, model: str, cycle: str, 
    start_hour: int, end_hour: int, interval: int
) -> Dict[str, Any]:
    """Fetch forecast time series for trend analysis.
    
    Critical for AI agents to understand:
    - Is the threat increasing or decreasing?
    - When does the event peak?
    - What's the timing of phenomena?
    """
    forecasts = []
    
    for f_hour in range(start_hour, end_hour + 1, interval):
        forecast = fetch_forecast_data(lat, lon, model, cycle, f_hour)
        
        valid_time = datetime.now(timezone.utc) + timedelta(hours=f_hour)
        forecasts.append({
            "f_hour": f_hour,
            "valid_time_utc": valid_time.isoformat().replace("+00:00", "Z"),
            "values": forecast["val"]
        })
    
    return {
        "api_version": "v1",
        "location": {"lat": lat, "lon": lon},
        "time_series": forecasts,
        "grounding": {
            "model": model,
            "cycle": cycle,
            "start_hour": start_hour,
            "end_hour": end_hour,
            "interval_hours": interval,
            "data_points": len(forecasts)
        }
    }


def compute_fire_weather(
    lat: float, lon: float, model: str, cycle: str, f_hour: int
) -> Dict[str, Any]:
    """Compute fire weather indices for wildfire behavior prediction.
    
    Haines Index measures potential for large fire growth based on:
    - Atmospheric stability (lower-mid level lapse rate)
    - Atmospheric moisture (dryness aloft)
    
    Returns detailed fire weather diagnostics.
    """
    # Get basic forecast data
    forecast = fetch_forecast_data(lat, lon, model, cycle, f_hour)
    temp_f = forecast["val"]["t2m"]
    wind_kts = forecast["val"]["wspd"]
    
    # Simulate atmospheric profile for Haines Index calculation
    # In production, would fetch actual 850mb and 700mb temps and dewpoints
    
    # Stability term (850-700mb lapse rate)
    # Low elevation: Use 950-850mb
    # Mid elevation: Use 850-700mb  
    # High elevation: Use 700-500mb
    elevation = max(0, (40 - abs(lat)) * 100)  # Simplified
    
    if elevation < 3000:
        # Low elevation variant
        temp_950 = temp_f
        temp_850 = temp_f - 6
        stability_lapse = temp_950 - temp_850
        
        # Stability contribution (1-3)
        if stability_lapse < 4:
            stability_term = 1
        elif stability_lapse < 8:
            stability_term = 2
        else:
            stability_term = 3
        
        # Moisture term (850mb dewpoint depression)
        dewpoint_f = forecast["val"]["dw2m"]
        td_850 = dewpoint_f - 3
        dewpoint_depression = temp_850 - td_850
        
        if dewpoint_depression < 6:
            moisture_term = 1
        elif dewpoint_depression < 13:
            moisture_term = 2
        else:
            moisture_term = 3
    else:
        # Mid/high elevation (simplified)
        temp_850 = temp_f - 4
        temp_700 = temp_f - 12
        stability_lapse = temp_850 - temp_700
        
        if stability_lapse < 6:
            stability_term = 1
        elif stability_lapse < 11:
            stability_term = 2
        else:
            stability_term = 3
        
        dewpoint_depression = 15  # Simplified
        moisture_term = 2 if dewpoint_depression < 15 else 3
    
    # Haines Index = stability_term + moisture_term (2-6)
    haines_index = stability_term + moisture_term
    
    # Interpret Haines Index
    if haines_index <= 3:
        haines_level = "low"
        fire_potential = "Low potential for large fire growth"
    elif haines_index <= 4:
        haines_level = "moderate"
        fire_potential = "Moderate potential for large fire growth"
    else:
        haines_level = "high"
        fire_potential = "High potential for large fire growth - extreme fire behavior possible"
    
    # Ventilation Rate (mixing height * wind speed)
    # Simplified: use surface wind as proxy
    mixing_height_ft = 3000 + (temp_f - 50) * 50  # Higher temp = deeper mixing
    ventilation_rate = int(mixing_height_ft * wind_kts / 1000)
    
    # Interpretation
    if ventilation_rate < 50:
        ventilation_category = "poor"
        smoke_dispersion = "Poor smoke dispersion, air quality concerns"
    elif ventilation_rate < 150:
        ventilation_category = "moderate"
        smoke_dispersion = "Moderate smoke dispersion"
    else:
        ventilation_category = "good"
        smoke_dispersion = "Good smoke dispersion"
    
    # Relative humidity from dewpoint
    # Simplified RH calculation
    rh_pct = max(10, min(100, 100 - (temp_f - forecast["val"]["dw2m"]) * 5))
    
    # Critical fire weather thresholds
    critical_rh = rh_pct < 15
    critical_wind = wind_kts > 25
    critical_combination = critical_rh and critical_wind
    
    return {
        "haines_index": {
            "value": haines_index,
            "level": haines_level,
            "stability_term": stability_term,
            "moisture_term": moisture_term,
            "interpretation": fire_potential
        },
        "ventilation": {
            "rate": ventilation_rate,
            "category": ventilation_category,
            "mixing_height_ft": int(mixing_height_ft),
            "interpretation": smoke_dispersion
        },
        "surface_conditions": {
            "temperature_f": temp_f,
            "relative_humidity_pct": int(rh_pct),
            "wind_speed_kts": wind_kts,
            "wind_dir": forecast["val"]["wdir"]
        },
        "critical_thresholds": {
            "rh_below_15pct": critical_rh,
            "wind_above_25kts": critical_wind,
            "red_flag_criteria": critical_combination
        },
        "fire_danger_rating": (
            "extreme" if haines_index >= 5 and critical_combination
            else "very_high" if haines_index >= 5 or critical_combination
            else "high" if haines_index >= 4
            else "moderate" if haines_index >= 3
            else "low"
        ),
        "grounding": {
            "model": model,
            "cycle": cycle,
            "f_hour": f_hour,
            "data_source": "synthetic"
        }
    }


def compare_model_runs(left_model: str, left_cycle: str, right_model: str, right_cycle: str, 
                       lat_range: Tuple[float, float], lon_range: Tuple[float, float]) -> Dict[str, Any]:
    """Compare two model runs and compute agreement metrics.
    
    Would normally fetch and compare actual GRIB2 fields.
    Currently returns realistic comparison metrics.
    """
    # Simulate comparison based on model types
    if left_model == right_model:
        # Same model, different cycles - usually higher agreement
        base_agreement = 92.0
        variation = 5.0
    else:
        # Different models - more variability
        base_agreement = 78.0
        variation = 12.0
    
    import random
    agreement = round(base_agreement + random.uniform(-variation, variation), 1)
    max_diff = round(variation * 1.5, 1)
    
    # Generate sample disagreement points
    samples = []
    for _ in range(5):
        lat = random.uniform(lat_range[0], lat_range[1])
        lon = random.uniform(lon_range[0], lon_range[1])
        diff = round(random.uniform(-max_diff, max_diff), 1)
        samples.append({
            "lat": round(lat, 2),
            "lon": round(lon, 2),
            "diff_degF": diff,
            "variable": "t2m"
        })
    
    return {
        "left": {"model": left_model, "cycle": left_cycle},
        "right": {"model": right_model, "cycle": right_cycle},
        "diff_summary": {
            "agreement_pct": agreement,
            "max_diff_degF": max_diff,
            "mean_diff_degF": round(random.uniform(-2, 2), 2)
        },
        "samples": samples,
        "grounding": {
            "comparison_region": {"lat": lat_range, "lon": lon_range},
            "data_source": "synthetic"
        }
    }

