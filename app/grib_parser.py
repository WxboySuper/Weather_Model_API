"""Real GRIB2 data parsing with cfgrib and xarray.

This module provides production-ready GRIB2 parsing for weather model data.
Replaces synthetic data with real NOMADS model output.
"""
import xarray as xr
import numpy as np
import tempfile
import os
from typing import Dict, Any, Optional, Tuple
from datetime import datetime, timezone


def parse_grib2_point(grib_bytes: bytes, lat: float, lon: float, variables: list[str]) -> Dict[str, float]:
    """Parse GRIB2 bytes and extract values at specific lat/lon point.
    
    Args:
        grib_bytes: Raw GRIB2 file bytes
        lat: Latitude (-90 to 90)
        lon: Longitude (-180 to 180)
        variables: List of variable names to extract (e.g., ['t2m', 'u10', 'v10'])
    
    Returns:
        Dictionary of variable_name: value at the requested point
        
    Note: Uses nearest neighbor interpolation for speed. For production,
    consider bilinear interpolation for smoother results.
    """
    # Write bytes to temporary file (cfgrib requires file path)
    with tempfile.NamedTemporaryFile(delete=False, suffix='.grib2') as tmp:
        tmp.write(grib_bytes)
        tmp_path = tmp.name
    
    try:
        # Open with cfgrib engine
        ds = xr.open_dataset(tmp_path, engine='cfgrib')
        
        # Normalize longitude to dataset convention (0-360 or -180-180)
        if 'longitude' in ds.coords:
            lon_coord = 'longitude'
        elif 'lon' in ds.coords:
            lon_coord = 'lon'
        else:
            raise ValueError("No longitude coordinate found in GRIB2 data")
        
        if 'latitude' in ds.coords:
            lat_coord = 'latitude'
        elif 'lat' in ds.coords:
            lat_coord = 'lat'
        else:
            raise ValueError("No latitude coordinate found in GRIB2 data")
        
        # Handle 0-360 lon convention
        ds_lon = lon
        if ds[lon_coord].values.min() >= 0:  # 0-360 convention
            if lon < 0:
                ds_lon = lon + 360
        
        # Select nearest point (fast)
        point = ds.sel({lat_coord: lat, lon_coord: ds_lon}, method='nearest')
        
        # Extract requested variables
        result = {}
        for var in variables:
            if var in point:
                value = float(point[var].values)
                result[var] = value
            else:
                result[var] = None  # Variable not in this GRIB message
        
        ds.close()
        return result
        
    finally:
        # Clean up temp file
        try:
            os.unlink(tmp_path)
        except:
            pass


def kelvin_to_fahrenheit(kelvin: float) -> float:
    """Convert Kelvin to Fahrenheit."""
    return (kelvin - 273.15) * 9/5 + 32


def kelvin_to_celsius(celsius: float) -> float:
    """Convert Kelvin to Celsius."""
    return celsius - 273.15


def ms_to_knots(ms: float) -> float:
    """Convert m/s to knots."""
    return ms * 1.94384


def pascal_to_mb(pascal: float) -> float:
    """Convert Pascals to millibars."""
    return pascal / 100


def extract_standard_variables(raw_data: Dict[str, float], units: str = "imperial") -> Dict[str, Any]:
    """Convert raw GRIB2 variables to standard API format.
    
    Args:
        raw_data: Raw variable values from GRIB2 (units as stored in file)
        units: "imperial" or "metric"
    
    Returns:
        Dictionary with standardized variable names and converted units
    """
    result = {}
    
    # Temperature at 2m
    if 't2m' in raw_data and raw_data['t2m'] is not None:
        temp_k = raw_data['t2m']
        result['t2m'] = round(kelvin_to_fahrenheit(temp_k), 1) if units == "imperial" else round(kelvin_to_celsius(temp_k), 1)
    
    # Dewpoint at 2m
    if 'd2m' in raw_data and raw_data['d2m'] is not None:
        dew_k = raw_data['d2m']
        result['dw2m'] = round(kelvin_to_fahrenheit(dew_k), 1) if units == "imperial" else round(kelvin_to_celsius(dew_k), 1)
    
    # Wind components at 10m
    if 'u10' in raw_data and 'v10' in raw_data:
        u = raw_data['u10'] or 0
        v = raw_data['v10'] or 0
        
        # Calculate speed and direction
        speed_ms = np.sqrt(u**2 + v**2)
        speed = round(ms_to_knots(speed_ms), 1) if units == "imperial" else round(speed_ms, 1)
        
        # Wind direction (meteorological convention: direction FROM)
        direction = (270 - np.degrees(np.arctan2(v, u))) % 360
        
        result['wspd'] = speed
        result['wdir'] = int(direction)
    
    # Gust
    if 'gust' in raw_data and raw_data['gust'] is not None:
        gust_ms = raw_data['gust']
        result['gust'] = round(ms_to_knots(gust_ms), 1) if units == "imperial" else round(gust_ms, 1)
    
    # Mean sea level pressure
    if 'msl' in raw_data and raw_data['msl'] is not None:
        result['mslp'] = round(pascal_to_mb(raw_data['msl']), 2)
    
    # CAPE
    if 'cape' in raw_data and raw_data['cape'] is not None:
        result['cape'] = int(raw_data['cape'])
    
    # CIN
    if 'cin' in raw_data and raw_data['cin'] is not None:
        result['cin'] = int(raw_data['cin'])
    
    # Precipitation
    if 'tp' in raw_data and raw_data['tp'] is not None:
        # Total precipitation in mm (convert to inches if imperial)
        precip = raw_data['tp']
        result['precip'] = round(precip * 0.0393701, 2) if units == "imperial" else round(precip, 1)
    
    return result


def parse_grib2_multi_level(grib_bytes: bytes, lat: float, lon: float, levels: list[int]) -> Dict[int, Dict[str, float]]:
    """Parse multi-level GRIB2 data for vertical soundings.
    
    Args:
        grib_bytes: Raw GRIB2 file bytes
        lat: Latitude
        lon: Longitude
        levels: Pressure levels in mb (e.g., [1000, 925, 850, 700, 500, 250])
    
    Returns:
        Dictionary mapping pressure level to {temp, u, v, height, rh}
    """
    with tempfile.NamedTemporaryFile(delete=False, suffix='.grib2') as tmp:
        tmp.write(grib_bytes)
        tmp_path = tmp.name
    
    try:
        # Open with cfgrib - may need filter_by_keys for multi-level
        datasets = []
        
        # Try to open multiple pressure level messages
        for level_mb in levels:
            try:
                ds = xr.open_dataset(
                    tmp_path,
                    engine='cfgrib',
                    backend_kwargs={'filter_by_keys': {'typeOfLevel': 'isobaricInhPa', 'level': level_mb}}
                )
                datasets.append((level_mb, ds))
            except:
                # Level not available
                continue
        
        result = {}
        
        for level_mb, ds in datasets:
            # Determine coordinate names
            lon_coord = 'longitude' if 'longitude' in ds.coords else 'lon'
            lat_coord = 'latitude' if 'latitude' in ds.coords else 'lat'
            
            # Handle longitude convention
            ds_lon = lon
            if ds[lon_coord].values.min() >= 0 and lon < 0:
                ds_lon = lon + 360
            
            # Select point
            point = ds.sel({lat_coord: lat, lon_coord: ds_lon}, method='nearest')
            
            level_data = {}
            
            # Temperature
            if 't' in point:
                level_data['temp'] = float(point['t'].values)
            
            # U/V wind
            if 'u' in point:
                level_data['u'] = float(point['u'].values)
            if 'v' in point:
                level_data['v'] = float(point['v'].values)
            
            # Geopotential height
            if 'gh' in point or 'z' in point:
                gh_var = 'gh' if 'gh' in point else 'z'
                level_data['height'] = float(point[gh_var].values)
            
            # Relative humidity
            if 'r' in point or 'rh' in point:
                rh_var = 'r' if 'r' in point else 'rh'
                level_data['rh'] = float(point[rh_var].values)
            
            result[level_mb] = level_data
            ds.close()
        
        return result
        
    finally:
        try:
            os.unlink(tmp_path)
        except:
            pass
