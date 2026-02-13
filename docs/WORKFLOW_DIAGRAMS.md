# AI Agent API Workflow - Visual Guide

## Complete Workflow Diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         AI AGENT (OpenClaw)                              │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  STEP 1: COMPREHENSIVE SCAN                                              │
│  GET /scan/synoptic-patterns?model=GFS&cycle=12Z                        │
│                                                                          │
│  Returns 7 categories + scan_summary:                                   │
│  • synoptic_features     → 4 areas found                                │
│  • heavy_precipitation   → 2 areas found (interest_level: high)         │
│  • severe_weather        → 3 areas found (interest_level: high)         │
│  • winter_weather        → 2 areas found (interest_level: high)         │
│  • fire_weather          → 1 area found  (interest_level: high)         │
│  • tropical              → 1 area found  (interest_level: moderate)     │
│  • temperature_extremes  → 1 area found  (interest_level: high)         │
│                                                                          │
│  scan_summary: {                                                         │
│    total_areas_of_interest: 13,                                         │
│    high_priority_count: 8,  ← AI FOCUSES ON THESE                       │
│    top_threats: ["Severe weather OK/AR", ...]                           │
│  }                                                                       │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  STEP 2: PRIORITIZE BY INTEREST LEVEL                                   │
│                                                                          │
│  Agent logic:                                                            │
│  high_priority = []                                                     │
│  for category in ["severe_weather", "winter_weather", "fire_weather"]: │
│      for area in scan[category]:                                        │
│          if area["interest_level"] == "high":                           │
│              high_priority.append(area)  ← 8 areas queued              │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  STEP 3: DRILL DOWN WITH SPECIALIZED ENDPOINTS                          │
│                                                                          │
│  For each high_priority area:                                           │
│                                                                          │
│  ┌────────────────────────────────────────────────────┐                │
│  │  SEVERE WEATHER (STP=4.2, Oklahoma/Arkansas)      │                │
│  │  Centroid: [35.0, -97.0]                          │                │
│  └───────────────────────┬────────────────────────────┘                │
│                          │                                              │
│                          ├─► GET /analysis/severe-wx                    │
│                          │   ?lat=35.0&lon=-97.0&model=HRRR            │
│                          │   Returns: STP, SCP, EHI, shear,            │
│                          │            storm motion, threat level        │
│                          │                                              │
│                          ├─► GET /analysis/hodograph                    │
│                          │   ?lat=35.0&lon=-97.0&model=RAP             │
│                          │   Returns: Wind profile for plotting         │
│                          │                                              │
│                          └─► GET /analysis/sounding                     │
│                              ?lat=35.0&lon=-97.0&model=RAP             │
│                              Returns: Full atmospheric profile          │
│                                                                          │
│  ┌────────────────────────────────────────────────────┐                │
│  │  WINTER WEATHER (Ice storm, Missouri)              │                │
│  │  Centroid: [39.5, -92.0]                          │                │
│  └───────────────────────┬────────────────────────────┘                │
│                          │                                              │
│                          ├─► GET /analysis/precip-type                  │
│                          │   ?lat=39.5&lon=-92.0&model=NAM            │
│                          │   Returns: Freezing rain confirmed          │
│                          │                                              │
│                          └─► GET /forecast/point                        │
│                              ?lat=39.5&lon=-92.0&model=NAM             │
│                              Returns: Temperature profile               │
│                                                                          │
│  ┌────────────────────────────────────────────────────┐                │
│  │  FIRE WEATHER (Critical, New Mexico)               │                │
│  │  Centroid: [34.5, -105.5]                         │                │
│  └───────────────────────┬────────────────────────────┘                │
│                          │                                              │
│                          └─► GET /forecast/point                        │
│                              ?lat=34.5&lon=-105.5&model=HRRR           │
│                              Returns: Winds, RH, temperature            │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  STEP 4: COMMUNICATE TO USER                                            │
│                                                                          │
│  Agent generates report:                                                 │
│                                                                          │
│  🚨 HIGH PRIORITY WEATHER ALERTS                                        │
│                                                                          │
│  🌪️ TORNADO THREAT - Oklahoma/Arkansas                                 │
│     STP: 4.2 (High), EHI: 3.1 (Significant)                            │
│     Storm motion: 215° @ 28 kts (Bunkers right)                         │
│     Timing: 18Z-03Z (afternoon into evening)                            │
│     → Monitor for tornado watches                                       │
│                                                                          │
│  🧊 ICE STORM - Missouri/Illinois                                       │
│     Ice accumulation: 0.35 inches (major impacts)                       │
│     Power outage risk: HIGH                                             │
│     → Expect widespread outages and travel paralysis                    │
│                                                                          │
│  🔥 CRITICAL FIRE WEATHER - New Mexico                                  │
│     Winds: 35 kts, RH: 12%                                              │
│     Red flag warning criteria exceeded                                   │
│     → Extreme fire behavior likely, avoid outdoor burning                │
│                                                                          │
│  ❄️ HEAVY SNOW - South Dakota                                          │
│     Total: 8.5 inches, Rate: 1.2 in/hr                                 │
│     Blizzard conditions with visibility < 0.25 mi                       │
│     → Major travel disruptions expected                                  │
│                                                                          │
│  Summary: 8 high-priority areas across CONUS                            │
│  Most active: Central Plains to Midwest                                 │
│  Source: GFS 12Z, valid 2026-02-10 15:00 UTC                           │
└─────────────────────────────────────────────────────────────────────────┘
```

## Alternative: No Interesting Weather

```
┌─────────────────────────────────────────────────────────────────────────┐
│  STEP 1: COMPREHENSIVE SCAN                                              │
│  GET /scan/synoptic-patterns?model=GFS&cycle=12Z                        │
│                                                                          │
│  scan_summary: {                                                         │
│    total_areas_of_interest: 2,                                          │
│    high_priority_count: 0,  ← NO HIGH-PRIORITY THREATS                  │
│    top_threats: []                                                       │
│  }                                                                       │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  STEP 2: AGENT DECISION                                                 │
│                                                                          │
│  if scan_summary["high_priority_count"] == 0:                           │
│      # No need to drill down                                            │
│      return "☀️ Quiet weather pattern across CONUS"                    │
└─────────────────────────────────────────────────────────────────────────┘
```

## Time-Efficient Workflow

**Traditional Approach (Inefficient):**
```
Query Location 1 → Query Location 2 → Query Location 3 → ... → Query Location N
          ↓                 ↓                 ↓                        ↓
     Analyze data      Analyze data      Analyze data           Analyze data
          ↓                 ↓                 ↓                        ↓
     Nothing interesting  Found something!  Nothing interesting   Nothing interesting

Problem: Wasted queries on uninteresting locations
```

**Interest-Driven Approach (Efficient):**
```
                    Scan entire CONUS once
                            ↓
                 Identify 8 areas of interest
                            ↓
        Query only those 8 specific locations
                            ↓
            All queries yield useful data!

Benefit: 100% hit rate on interesting weather
```

## Data Flow Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          WEATHER MODEL DATA                              │
│                    (HRRR, RAP, GFS, NAM, GEFS)                          │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 │ GRIB2 Files (via NOMADS)
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                   NIMBUS WEATHER MODEL API                               │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────┐      │
│  │  COMPREHENSIVE SCAN ENGINE                                    │      │
│  │  Analyzes: Heights, Temps, Winds, Precip, Stability         │      │
│  │  Detects: 7 weather categories                               │      │
│  │  Prioritizes: interest_level assignment                      │      │
│  └────────────────────────┬─────────────────────────────────────┘      │
│                           │                                              │
│                           ├─► /scan/synoptic-patterns                   │
│                           │                                              │
│  ┌────────────────────────┴─────────────────────────────────────┐      │
│  │  SPECIALIZED ANALYSIS MODULES                                 │      │
│  │  - Severe Weather (STP/SCP/EHI calculator)                   │      │
│  │  - Hodograph (Wind profile extractor)                        │      │
│  │  - Sounding (Thermodynamic profiler)                         │      │
│  │  - Ensemble (Statistical aggregator)                         │      │
│  └────────┬─────────┬──────────┬─────────────┬─────────────────┘      │
│           │         │          │             │                          │
│           ▼         ▼          ▼             ▼                          │
│   /severe-wx  /hodograph  /sounding  /ensemble/stats                   │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 │ JSON Responses
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                    AI AGENT (OpenClaw)                                   │
│                                                                          │
│  Decision Engine:                                                        │
│  1. Scan → Identify interesting weather                                 │
│  2. Prioritize → Focus on high interest_level                           │
│  3. Analyze → Get detailed parameters                                   │
│  4. Communicate → Format for user                                       │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 │ Natural Language
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                              USER                                        │
│                                                                          │
│  Receives:                                                               │
│  • High-priority weather alerts                                         │
│  • Technical details when needed                                        │
│  • Appropriate level of detail                                          │
│  • Transparent data provenance                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

## Parallel Processing Example

```
                        Scan returns 5 high-priority areas
                                     ↓
                    ┌────────────────┼────────────────┐
                    │                │                │
                    ▼                ▼                ▼
            Severe WX OK      Ice Storm MO    Heavy Snow SD
            [35.0,-97.0]      [39.5,-92.0]    [42.5,-101.5]
                    │                │                │
            ┌───────┼───────┐        │                │
            ▼       ▼       ▼        ▼                ▼
       severe-wx hodograph sounding precip-type  forecast/point
            │       │       │        │                │
            └───────┴───────┴────────┴────────────────┘
                                     │
                          All requests complete
                                     ▼
                        Generate comprehensive report

Time saved: 5 parallel requests vs 5 sequential requests
Efficiency: ~70-80% faster for multi-area investigation
```

## Error Handling Flow

```
┌─────────────────────────────────────────────────────────────────────────┐
│  GET /scan/synoptic-patterns                                            │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                 ┌───────────────┴───────────────┐
                 │                               │
                 ▼                               ▼
            SUCCESS (200)                   ERROR (4xx/5xx)
                 │                               │
    ┌────────────┴────────────┐                 │
    │                         │                 ▼
    ▼                         ▼            Agent fallback:
high_priority > 0      high_priority = 0   - Retry with different model
    │                         │            - Use cached previous scan
    │                         │            - Return "Data unavailable"
    ▼                         ▼
Drill down              Quick response
with specialized        "Quiet weather"
endpoints

IF specialized endpoint fails:
    - Skip that specific area
    - Continue with other areas
    - Note in final report: "Some data unavailable"
```

## Best Practice: Caching for Efficiency

```
Agent maintains cache:

┌──────────────────────────────────────┐
│  CACHE: Last Scan Results            │
│  Timestamp: 2026-02-10 15:00 UTC     │
│  TTL: 30 minutes                     │
├──────────────────────────────────────┤
│  high_priority_areas: [              │
│    {type: "tornado_risk", ...},      │
│    {type: "ice_storm", ...}          │
│  ]                                   │
└──────────────────────────────────────┘
         │
         ▼
User: "What's the weather looking like?"
         │
         ▼
Agent checks cache:
  - If < 30 min old: Use cached scan
  - If > 30 min old: Request new scan
         │
         ▼
Respond with current threats
```

## Conclusion

The workflow is optimized for AI agent efficiency:

1. **Single comprehensive scan** replaces hundreds of blind queries
2. **Interest-level prioritization** ensures focus on important weather
3. **Parallel specialized requests** for detailed analysis
4. **Structured responses** enable easy parsing and communication
5. **Built-in grounding** provides transparency

This design makes OpenClaw (or any AI weather agent) highly effective at:
- 🎯 Finding interesting weather without blind searching
- ⚡ Quickly assessing threat levels
- 📊 Drilling down only where needed
- 💬 Communicating appropriately to users
- 🔍 Maintaining data provenance
