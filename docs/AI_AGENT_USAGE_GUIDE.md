# AI Agent Usage Guide - Nimbus Weather Model API

## Overview

This API is designed **specifically for AI agents** (particularly OpenClaw) to efficiently process and communicate weather model data. The design philosophy prioritizes:

1. **Efficient JSON responses** - Optimized for programmatic parsing
2. **Interest-driven scanning** - Find noteworthy weather automatically
3. **Progressive detail retrieval** - Scan broadly, then drill down into areas of interest
4. **Grounding metadata** - Every response includes provenance for transparency

## Recommended Workflow for AI Agents

### 1. Start with the Comprehensive Weather Scan

**Endpoint:** `/scan/synoptic-patterns`

This is the **"interesting weather finder"** - use it first to scan CONUS for anything meteorologically noteworthy.

```python
import httpx

# Step 1: Scan for interesting weather
scan_response = httpx.get("http://localhost:8000/scan/synoptic-patterns", params={
    "model": "GFS",
    "cycle": "12Z",
    "f_hour": 0  # 0=analysis, 6=6hr forecast, 12=12hr forecast, etc.
}).json()

# The scan returns categorized areas of interest:
# - synoptic_features (ridges, troughs, jets, fronts)
# - heavy_precipitation (rainfall, snowfall)
# - severe_weather (tornado/supercell/wind threats)
# - winter_weather (snow, ice, cold)
# - fire_weather (critical fire conditions)
# - tropical (development potential)
# - temperature_extremes (extreme cold/heat)
# - scan_summary (high-level overview with priority counts)
# - grounding (CRITICAL: model, cycle, forecast_hour, valid_time, etc.)
```

**Key Fields for AI Decision-Making:**

- `interest_level`: "high", "moderate", "low" - **prioritize high-interest areas**
- `centroid` or `bbox`: Location for follow-up detailed queries
- `description`: Human-readable context for user communication
- `type`: Specific weather phenomenon type

### 2. Prioritize Areas Based on Interest Level

```python
# Agent logic: Focus on high-priority threats first
high_priority_areas = []

for area in scan_response["severe_weather"]:
    if area["interest_level"] == "high":
        high_priority_areas.append({
            "category": "severe_weather",
            "area": area
        })

for area in scan_response["winter_weather"]:
    if area["interest_level"] == "high":
        high_priority_areas.append({
            "category": "winter_weather",
            "area": area
        })

# Use scan_summary for quick assessment
summary = scan_response["scan_summary"]
print(f"Found {summary['high_priority_count']} high-priority areas")
print(f"Top threats: {summary['top_threats']}")
```

### 3. Drill Down with Specific Analysis Endpoints

Once you've identified interesting areas from the scan, use specialized endpoints for detailed analysis:

#### For Severe Weather Areas

```python
# Agent found a severe weather area from scan
severe_area = scan_response["severe_weather"][0]
lat, lon = severe_area["centroid"]

# Get detailed severe weather parameters
severe_details = httpx.get("http://localhost:8000/analysis/severe-wx", params={
    "lat": lat,
    "lon": lon,
    "model": "HRRR",
    "f_hour": 3
}).json()

# Check specific tornado threat
if severe_details["severe_parameters"]["stp"] > 2:
    # Get hodograph for storm motion analysis
    hodograph = httpx.get("http://localhost:8000/analysis/hodograph", params={
        "lat": lat,
        "lon": lon,
        "model": "RAP"
    }).json()
    
    storm_motion = severe_details["storm_motion"]["bunkers_right"]
    # Agent can now describe the complete severe weather scenario
```

#### For Winter Weather Areas

```python
# Agent found winter weather threat from scan
winter_area = scan_response["winter_weather"][0]
lat, lon = winter_area["centroid"]

# Get precipitation type details
precip_type = httpx.get("http://localhost:8000/analysis/precip-type", params={
    "lat": lat,
    "lon": lon,
    "model": "NAM",
    "f_hour": 12
}).json()

if precip_type["precip_type"] == "freezing_rain":
    # High-impact ice storm scenario - alert user immediately
    print(f"🚨 Ice storm threat: {winter_area['description']}")
```

#### For Any Point of Interest

```python
# Get full atmospheric sounding for any location
sounding = httpx.get("http://localhost:8000/analysis/sounding", params={
    "lat": lat,
    "lon": lon,
    "model": "RAP"
}).json()

# Check stability
if sounding["cape"] > 1500 and sounding["cin"] > -50:
    print("Unstable atmosphere with weak cap - convection likely")
```

### 4. Assess Forecast Uncertainty with Ensembles

For medium-range forecasts (3-10 days), use ensemble statistics to communicate uncertainty:

```python
# Get ensemble spread for a specific location
ensemble = httpx.get("http://localhost:8000/ensemble/stats", params={
    "lat": 42.0,
    "lon": -85.0,
    "cycle": "00Z",
    "f_hour": 120,  # 5-day forecast
    "variable": "t2m"
}).json()

mean = ensemble["ensemble_statistics"]["mean"]
spread = ensemble["ensemble_statistics"]["std_dev"]
confidence = ensemble["spread_info"]["confidence"]

# Agent communicates uncertainty appropriately
if confidence == "low":
    print(f"Temperature forecast: {mean}°F (low confidence, high spread ±{spread}°F)")
else:
    print(f"Temperature forecast: {mean}°F (high confidence)")
```

## Complete AI Agent Example: Daily Weather Brief

```python
import httpx
from datetime import datetime

class WeatherAgent:
    def __init__(self, base_url="http://localhost:8000"):
        self.base_url = base_url
    
    def generate_daily_brief(self):
        """AI agent workflow: Scan, prioritize, analyze, communicate."""
        
        # STEP 1: Comprehensive CONUS scan
        scan = httpx.get(f"{self.base_url}/scan/synoptic-patterns", params={
            "model": "GFS",
            "cycle": "12Z",
            "f_hour": 0  # Analysis (current conditions)
        }).json()
        
        summary = scan["scan_summary"]
        grounding = scan["grounding"]
        
        # STEP 2: Build prioritized threat list
        threats = []
        
        # Check each category for high-interest areas
        for area in scan["severe_weather"]:
            if area["interest_level"] == "high":
                lat, lon = area["centroid"]
                # Get detailed analysis
                details = httpx.get(f"{self.base_url}/analysis/severe-wx", params={
                    "lat": lat, "lon": lon, "model": "HRRR"
                }).json()
                threats.append({
                    "priority": 1,
                    "category": "Severe Weather",
                    "description": area["description"],
                    "details": f"STP: {details['severe_parameters']['stp']}, "
                              f"Threat: {details['severe_parameters']['interpretation']['tornado_threat']}"
                })
        
        for area in scan["winter_weather"]:
            if area["interest_level"] == "high":
                threats.append({
                    "priority": 1,
                    "category": "Winter Weather",
                    "description": area["description"],
                    "details": f"Snow: {area.get('snow_total_inches', 'N/A')} in, "
                              f"Rate: {area.get('snow_rate_in_hr', 'N/A')} in/hr"
                })
        
        for area in scan["heavy_precipitation"]:
            if area["interest_level"] == "high":
                threats.append({
                    "priority": 2,
                    "category": "Heavy Precipitation",
                    "description": area["description"],
                    "details": f"Total: {area.get('total_6hr_inches', area.get('total_12hr_inches'))} in"
                })
        
        # STEP 3: Generate human-readable brief with proper grounding
        brief = f"# Weather Brief - {datetime.now().strftime('%Y-%m-%d %H:%M UTC')}\n\n"
        brief += f"## CONUS Scan Summary\n"
        brief += f"- **Valid Time:** {grounding['data_timestamp']} ({grounding['timeframe_description']})\n"
        brief += f"- **Model:** {grounding['model']} cycle {grounding['cycle']}\n"
        brief += f"- **Total areas of interest:** {summary['total_areas_of_interest']}\n"
        brief += f"- **High priority:** {summary['high_priority_count']}\n"
        brief += f"- **Most active region:** {summary['most_active_region']}\n\n"
        
        if threats:
            brief += f"## Priority Threats\n\n"
            for threat in sorted(threats, key=lambda x: x["priority"]):
                brief += f"### {threat['category']}\n"
                brief += f"{threat['description']}\n"
                brief += f"**Details:** {threat['details']}\n\n"
        else:
            brief += "## No significant weather threats identified\n"
        
        brief += f"\n---\n_Data from {grounding['model']} {grounding['cycle']} run, "
        brief += f"valid {grounding['valid_time']}_\n"
        
        return brief
    
    def investigate_location(self, lat, lon, reason="User request"):
        """Deep-dive investigation of a specific location."""
        
        print(f"🔍 Investigating {lat}, {lon} - Reason: {reason}")
        
        # Multi-model point forecast
        forecast = httpx.get(f"{self.base_url}/forecast/summary/{lat}/{lon}").json()
        
        # Atmospheric profile
        sounding = httpx.get(f"{self.base_url}/analysis/sounding", params={
            "lat": lat, "lon": lon, "model": "RAP"
        }).json()
        
        # Severe weather diagnostics
        severe = httpx.get(f"{self.base_url}/analysis/severe-wx", params={
            "lat": lat, "lon": lon, "model": "HRRR"
        }).json()
        
        # Build comprehensive report
        report = {
            "location": {"lat": lat, "lon": lon},
            "current_conditions": forecast["near"]["val"],
            "stability": {
                "cape": sounding["cape"],
                "cin": sounding["cin"],
                "interpretation": "Unstable" if sounding["cape"] > 1000 else "Stable"
            },
            "severe_threat": {
                "tornado": severe["severe_parameters"]["interpretation"]["tornado_threat"],
                "supercell": severe["severe_parameters"]["interpretation"]["supercell_threat"],
                "stp": severe["severe_parameters"]["stp"]
            }
        }
        
        return report

# Usage
agent = WeatherAgent()

# Daily automated brief
brief = agent.generate_daily_brief()
print(brief)

# Investigate a specific location based on scan findings
report = agent.investigate_location(35.0, -97.0, reason="High STP from scan")
print(report)
```

## Agent Communication Templates

### High-Impact Weather Detected

```python
def format_high_impact_alert(area):
    """Format an urgent weather alert for the user."""
    
    templates = {
        "tornado_risk": "🌪️ **TORNADO THREAT** - {description}\n"
                       "📍 Location: {location}\n"
                       "⏰ Timing: {timing}\n"
                       "📊 STP: {stp} (>1 = moderate, >4 = high)\n"
                       "💡 Recommend: Monitor for watches/warnings",
        
        "heavy_snow": "❄️ **HEAVY SNOW** - {description}\n"
                     "📍 Location: {location}\n"
                     "📏 Total: {total} inches\n"
                     "⚠️ Impacts: {impacts}",
        
        "ice_accumulation": "🧊 **ICE STORM** - {description}\n"
                           "📍 Location: {location}\n"
                           "📏 Ice: {ice} inches\n"
                           "⚡ Power outage risk: {risk}",
        
        "critical_fire": "🔥 **CRITICAL FIRE WEATHER** - {description}\n"
                        "📍 Location: {location}\n"
                        "💨 Winds: {wind} kts\n"
                        "💧 RH: {rh}%"
    }
    
    return templates.get(area["type"], area["description"]).format(**area)
```

### Routine Weather Summary

```python
def format_routine_summary(scan_summary):
    """Format a casual weather summary when nothing significant is happening."""
    
    if scan_summary["high_priority_count"] == 0:
        return "☀️ Quiet weather pattern across CONUS. No significant threats identified."
    else:
        threats = ", ".join(scan_summary["top_threats"])
        return f"🌐 Active weather pattern: {threats}. Would you like details on any of these?"
```

## Best Practices for AI Agents

### 1. Always Start with the Scan

❌ **Don't:** Query individual locations randomly
```python
# Inefficient - blind querying
response = httpx.get("/analysis/severe-wx", params={"lat": 40, "lon": -95})
```

✅ **Do:** Scan first, then drill down
```python
# Efficient - targeted investigation
scan = httpx.get("/scan/synoptic-patterns").json()
for area in scan["severe_weather"]:
    if area["interest_level"] == "high":
        details = httpx.get("/analysis/severe-wx", params={
            "lat": area["centroid"][0], "lon": area["centroid"][1]
        }).json()
```

### 2. Use Interest Levels for Prioritization

```python
# Agent decision logic
HIGH_PRIORITY = ["high"]
NEEDS_IMMEDIATE_ALERT = ["tornado_risk", "ice_accumulation", "extreme_cold"]

for category in ["severe_weather", "winter_weather", "fire_weather"]:
    for area in scan[category]:
        if area["interest_level"] in HIGH_PRIORITY:
            if area["type"] in NEEDS_IMMEDIATE_ALERT:
                send_urgent_notification(area)
            else:
                add_to_daily_brief(area)
```

### 3. Provide Appropriate Detail Level

**For High-Impact Events:** Detailed technical analysis
```python
if severe["severe_parameters"]["stp"] > 4:
    # Provide comprehensive details: STP, EHI, shear, storm motion, hodograph
    return detailed_severe_weather_report(severe, hodograph)
```

**For Routine Weather:** Simple summary
```python
if scan["scan_summary"]["high_priority_count"] == 0:
    return "Quiet weather pattern, nothing noteworthy."
```

### 4. Include Grounding Metadata in Communications

**CRITICAL:** The `/scan/synoptic-patterns` endpoint includes comprehensive grounding metadata so AI agents always know WHEN the data is from.

```python
scan = httpx.get("/scan/synoptic-patterns", params={
    "model": "GFS",
    "cycle": "00Z",
    "f_hour": 12  # Optional: scan 12-hour forecast instead of analysis (default: 0)
}).json()

# Grounding structure:
grounding = scan["grounding"]
# {
#   "model": "GFS",
#   "cycle": "00Z",
#   "forecast_hour": 12,
#   "model_init_time": "2026-02-11T00:00:00Z",  # When model run started
#   "valid_time": "2026-02-11T12:00:00Z",       # When patterns are valid for
#   "scan_execution_time": "2026-02-11T02:41:21Z",
#   "timeframe_description": "12-hour forecast",  # Human-readable
#   "data_timestamp": "2026-02-11 12Z",
#   "is_analysis": false,
#   "is_forecast": true
# }

# AI communication example with proper timeframe context:
def format_scan_report(scan_data):
    """Communicate scan results with proper temporal context."""
    grounding = scan_data["grounding"]
    summary = scan_data["scan_summary"]
    
    message = f"**Weather Scan Report**\n"
    message += f"Valid: {grounding['data_timestamp']} ({grounding['timeframe_description']})\n"
    message += f"Model: {grounding['model']} cycle {grounding['cycle']}\n\n"
    
    if summary["high_priority_count"] > 0:
        message += f"🚨 {summary['high_priority_count']} high-priority areas identified:\n"
        for threat in summary["top_threats"]:
            message += f"  • {threat}\n"
    else:
        message += "No high-priority weather threats at this time.\n"
    
    # Footer with data provenance
    message += f"\n_Data from {grounding['model']} {grounding['cycle']} "
    message += f"run, valid {grounding['valid_time']}_"
    
    return message
```

**Why Grounding Matters for AI Agents:**

1. **Temporal Accuracy**: User knows if data is current analysis (f_hour=0) or future forecast
2. **Model Context**: Different models have different strengths (HRRR for short-range, GFS for long-range)
3. **Data Freshness**: `scan_execution_time` vs `model_init_time` shows data latency
4. **Verification**: Users can independently verify by checking model run times

### 5. Handle Multi-Model Comparisons

```python
def compare_models_for_uncertainty(lat, lon):
    """Compare multiple models to assess forecast confidence."""
    
    models = ["HRRR", "RAP", "NAM"]
    forecasts = []
    
    for model in models:
        fc = httpx.get("/forecast/point", params={
            "lat": lat, "lon": lon, "model": model, "f_hour": 6
        }).json()
        forecasts.append(fc["val"]["t2m"])
    
    spread = max(forecasts) - min(forecasts)
    
    if spread > 10:
        return f"Low confidence - models disagree by {spread}°F"
    else:
        return f"High confidence - models in good agreement"
```

## Error Handling for AI Agents

```python
def robust_weather_query(endpoint, params, max_retries=3):
    """Robust query with fallback logic."""
    
    for attempt in range(max_retries):
        try:
            response = httpx.get(f"{base_url}{endpoint}", params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        
        except httpx.TimeoutException:
            if attempt == max_retries - 1:
                return {"error": "Service timeout", "fallback": "Try broader scan"}
        
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return {"error": "Data not available", "fallback": "Try different model/cycle"}
            elif e.response.status_code == 500:
                return {"error": "Server error", "fallback": "Try again later"}
    
    return {"error": "Max retries exceeded"}
```

## Performance Optimization

### Batch Requests Where Possible

```python
import asyncio
import httpx

async def investigate_multiple_areas(areas):
    """Parallel requests for multiple areas of interest."""
    
    async with httpx.AsyncClient() as client:
        tasks = [
            client.get(f"{base_url}/analysis/severe-wx", params={
                "lat": area["centroid"][0],
                "lon": area["centroid"][1]
            })
            for area in areas if area["interest_level"] == "high"
        ]
        
        results = await asyncio.gather(*tasks)
        return [r.json() for r in results]

# Agent processes all high-priority areas in parallel
high_priority = [a for a in scan["severe_weather"] if a["interest_level"] == "high"]
detailed_analyses = asyncio.run(investigate_multiple_areas(high_priority))
```

## Conclusion

The Nimbus Weather Model API is designed to make AI weather agents **efficient and effective**:

1. **Scan first** (`/scan/synoptic-patterns`) - Find interesting weather automatically
2. **Prioritize** using `interest_level` fields
3. **Drill down** with specific analysis endpoints
4. **Communicate** with appropriate detail level and provenance
5. **Handle uncertainty** with ensemble statistics

This workflow enables agents like OpenClaw to provide valuable weather insights without overwhelming users with irrelevant data or missing critical threats.
