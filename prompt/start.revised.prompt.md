# DEVELOPMENT PROMPT: NIMBUS WEATHER MODEL API (NWM-API) - REVISED

## OBJECTIVE
Build a high-performance Python-based API that serves as a "Truth Layer" for the Nimbus AI agent. The API must process raw GRIB2 data from NOMADS (NOAA) for the RAP, HRRR, and GFS models, grounding the agent’s reasoning in verified data and pre-calculated meteorological insights. Responses are machine-readable JSON (no narrative text) with a required `grounding` object for provenance.

---

## Quick changes summary
- Add: API versioning and base path guidance.
- Add: Auth, rate-limiting, and telemetry recommendations.
- Add: explicit error / paging / async job schemas for heavy endpoints.
- Add: raw-data access and byte-range retrieval guidance (IDX + GRIB2).
- Add: consistent unit conventions, variable catalog, and sample responses.

---

## 1. CORE ARCHITECTURAL REQUIREMENTS
- SOURCE: Pull data via NOMADS (primary) or AWS S3 NOAA Big Data (backup) using GRIB2 byte-range slicing (IDX files) to minimize latency/bandwidth. Prefer streaming reads and pre-cached hourly tiles for high-frequency queries.
- API VERSIONING: Serve under `/v1/` (e.g., `/v1/forecast/point`). Include `api_version` in responses.
- TOKEN MINIMALISM: Standardize variable short-names and flatten JSON objects to minimize token counts for downstream LLM consumption.
- PROOF OF ORIGIN: Every prognostic response MUST include a `grounding` object with at minimum: `model` (string), `cycle` (ISO cycle label), `f_hour` (int), `valid_time_utc` (ISO8601). Extend with `source_url` when available for debugability.
- TIERED LOGIC:
    - RAP (13km): Default for <1h "right-now" dynamics and vertical analysis.
    - HRRR (3km): Default for 1-18h convective/local detail.
    - GFS (0.25°): Default for 18h to 10-day synoptic/global trends.

---

## 1.1 Variable catalog & units (canonical)
- `t2m`: 2 m temperature, degF (store internally SI but return configurable units).
- `dw2m`: 2 m dew point, degF.
- `wspd`: wind speed, kts.
- `wdir`: wind direction, degrees (meteorological).
- `gust`: 10m gust, kts.
- `mslp`: mean sea level pressure, mb.
- `cape`: surface CAPE, J/kg.
- `ref`: simulated reflectivity, dBZ.
- `qpf`: liquid precipitation, inches (over requested interval).

Clients may request units via query param `units=metric|imperial|native`.

---

## 2. INFRASTRUCTURE & SYNC ENDPOINTS

### [EP1] GET /v1/system/status
DESCRIPTION: Returns ingestion status and estimated arrival times for the latest cycles for each model.
FIELDS:
- `last_cycle`: {model: cycle}
- `next_est_utc`: {model: ISO8601}
- `sync_delay_mins`: {model: minutes}
- `ingestion_status`: {model: "ok"|"partial"|"missing"}
NOTES: Include `cache_etag` for quick client cache validation.

---

## 2.1 Health & metrics
- `GET /v1/system/health` — returns service health (db, fetcher, queue).
- `GET /v1/system/metrics` — Prometheus-friendly metrics endpoint.

---

## 3. GROUNDING & POINT-SPECIFIC ENDPOINTS

### [EP2] GET /v1/forecast/summary/{lat}/{lon}
DESCRIPTION: The primary discovery tool that returns a compact multi-model summary for a point.
LOGIC: Auto-selects the appropriate model slices per the Tiered Logic, returns near/short/long buckets.
QUERY: `lat`, `lon`, optional `time` (UTC), `units`, `verbose=true|false` (default false).
RETURN: Compact JSON with keys `near`, `short`, `long` each containing `val` + `grounding`.
PAGINATION: Not needed (single point) but include `generated_at_utc`.

### Sample (compact) response shape
```json
{ "api_version":"v1","generated_at_utc":"2026-02-10T15:02Z",
  "near": {"val": {"t2m": 50}, "grounding": {"model":"RAP","cycle":"15Z","f_hour":0,"valid_time_utc":"2026-02-10T15:00Z"}},
  "short": {...}, "long": {...}
}
```

### [EP3] GET /v1/forecast/point
DESCRIPTION: Return interpolated point variables for a requested `model`/`cycle`/`f_hour` (auto-detect allowed).
PARAMS: `lat`, `lon`, `model` (optional), `cycle` (optional), `f_hour` (required if model provided), `units`.
RETURN: `{ "val": {...}, "grounding": {...} }` as canonical schema below.

---

## 4. CONUS-WIDE ANOMALY & PATTERN SCANNING

Large scans are heavy — provide both synchronous filtered results and async job-based scans.

### [EP4] POST /v1/scan/anomalies
DESCRIPTION: Accepts scan `filters` and returns either immediate hits (when small) or enqueues a job.
BODY: `{filters: {...}, bbox: [W,S,E,N], models: ["HRRR","GFS"], window_hours: 6, callback_url: optional}`
RETURN (sync): `hits` page (with pagination). For large scans return `202 Accepted` with `job_id` and `status_url`.

THRESHOLDS (configurable): same detection rules, but thresholds should be parameters in `filters` to tune sensitivity.

### [EP4b] GET /v1/scan/jobs/{job_id}
Return job status, partial counts, and link to compressed results (NDJSON or gzipped JSON).

### [EP5] GET /v1/scan/synoptic-patterns
DESCRIPTION: Detect troughs/ridges/jets/vorticity. Return array of features with centroid, extent, intensity, and `grounding` (which model/cycle/level produced feature).
PAGINATION: Use `page`/`limit`. Include `approximate_coverage_km2` for prioritization.

---

## 5. ADVANCED METEOROLOGICAL PROCESSING

### [EP6] GET /v1/analysis/compare
Query params: `mode=cycle_diff|model_diff`, `left_model`, `left_cycle`, `right_model`, `right_cycle`, `region`.
Return: `diff_summary` with numeric agreement metrics and sample grid point disagreements (capped list).

### [EP7] GET /v1/analysis/sounding
Return simplified sounding arrays with optional `pressure_levels` param. Include `capping_index`, `lfc`, `lcl` when calculable.

### [EP8] GET /v1/analysis/precip-type
Return: `{type: "Rain", confidence_pct: 87, reasoning: {thickness: 5420, wetbulb_sfc: 1.2}}` — keep `reasoning` optional and machine-structured.

---

## 6. RAW DATA / BYTERANGE ACCESS
- `GET /v1/data/grib` — Returns signed URL or byte-range capable proxy to specific GRIB2 file segments via IDX. Params: `model`, `cycle`, `f_hour`, `var`.
- Implementation note: support HTTP `Range` and preserve original NOAA headers where possible for traceability.

---

## 7. SECURITY, RATE LIMITS & OPERATIONS
- AUTH: API key or OAuth2 client credentials; include `x-api-key` header option for lightweight clients.
- RATE LIMIT: default 120 req/min per key; stricter for heavy scan endpoints and GRIB byte-range retrieval.
- AUDIT: Log request grounding requests and source_url access for reproducibility.

---

## 8. SCHEMAS: errors, grounding, and job responses
- Error (all endpoints): `{code:int, error:string, details:optional}` with HTTP codes aligned to semantics.
- Grounding (canonical): `{model:string, cycle:string, f_hour:int, valid_time_utc:string, source_url?:string}`
- Job response: `{job_id:string, status:queued|running|finished|failed, result_url?:string, submitted_at:ISO}`

---

## 9. TOKEN MINIMIZATION / CLIENT OPTIONS
- Default responses use compact keys (`val`, `grounding`, `api_version`) and minimal decimal precision (2-3 significant digits) to reduce downstream LLM context size.
- `verbose=true` expands fields for debugging (full arrays, intermediate diagnostics).

---

## 10. DEV OPS & TESTS
- Offer an OpenAPI (Swagger) spec generated from the same source of truth.
- Provide unit tests for interpolation, byte-range reads, and the anomaly detection thresholds.
- Recommend containerized deployment with autoscaling workers for scan jobs and a fast in-memory cache (Redis) for point queries.

---

## 11. NOTES AND RECOMMENDATIONS
- Make the anomaly thresholds tunable at runtime (config + per-request override) to avoid hard-coded operational surprises.
- Provide a `/v1/metadata/variables` endpoint that lists available variables, levels, native units and descriptions.
- Ensure all timestamps are strictly UTC and ISO8601.

---

## 12. EXAMPLE compact forecast/point (final)
```json
{"api_version":"v1","val":{"t2m":72.1,"dw2m":62.4,"wspd":12},"grounding":{"model":"HRRR","cycle":"12Z","f_hour":3,"valid_time_utc":"2026-02-10T15:00Z"}}
```

---

If you want, I can now:
- scaffold an OpenAPI specification for these endpoints, or
- generate a minimal FastAPI server with stubs for `/v1/forecast/point`, `/v1/scan/anomalies`, and `/v1/data/grib`.
