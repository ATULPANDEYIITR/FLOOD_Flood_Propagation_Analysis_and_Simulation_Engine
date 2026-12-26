# FLOOD HTTP API

The web application exposes a versioned REST interface under `/api/v1`. Interactive documentation is generated at `/docs`.

When `FLOOD_API_KEY` is configured, send it in the `X-API-Key` request header. The dashboard accepts the key for the current browser session and does not write it to local storage.

## Health

```http
GET /healthz
```

This endpoint is intentionally unauthenticated so container health checks can use it. It returns HTTP 200 when the C++ engine binary is present and HTTP 503 when the engine cannot be found.

## Limits

```http
GET /api/v1/limits
X-API-Key: your-api-key
```

Returns the upload, grid, workload, concurrency, and timeout limits.

## Create a simulation

```http
POST /api/v1/simulations
Content-Type: multipart/form-data
X-API-Key: your-api-key
```

Required multipart file:

- `file`: rectangular, headerless DEM CSV; elevations in metres.

Optional form fields and defaults:

| Field | Default | Meaning |
|---|---:|---|
| `rainfall_mm_per_hour` | 50 | Uniform rainfall intensity |
| `duration_hours` | 1 | Total duration |
| `time_step_seconds` | 60 | Maximum time-step length |
| `cell_size_m` | 30 | Square cell width |
| `infiltration_mm_per_hour` | 0 | Constant infiltration capacity |
| `routing_rate_per_second` | 0.005 | Simplified surface-routing coefficient |
| `edge_drainage_rate_per_second` | 0 | Boundary drainage coefficient |
| `flood_depth_threshold_m` | 0.1 | Flooded-cell counting threshold |
| `output_interval_steps` | 10 | Time-series sampling interval |

Successful requests return a JSON manifest containing the run ID, configuration, engine summary, downsampled heatmap preview, and artifact URLs. The simulation endpoint is synchronous: it returns after the C++ engine finishes.

Example:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/simulations \
  -H "X-API-Key: your-api-key" \
  -F "file=@examples/elevation.csv" \
  -F "rainfall_mm_per_hour=35" \
  -F "duration_hours=0.1" \
  -F "time_step_seconds=60" \
  -F "cell_size_m=30"
```

## Retrieve a run

```http
GET /api/v1/simulations/{run_id}
X-API-Key: your-api-key
```

The manifest is persisted with the run artifacts and can be retrieved after an application restart, provided the data directory or volume remains available.

## Download an artifact

```http
GET /api/v1/simulations/{run_id}/artifacts/depth_final.csv
GET /api/v1/simulations/{run_id}/artifacts/water_surface_final.csv
GET /api/v1/simulations/{run_id}/artifacts/summary.json
X-API-Key: your-api-key
```

Only the three listed artifact names are accepted. Unknown run IDs and artifact names return HTTP 404.

## Response codes

| Code | Meaning |
|---|---|
| 200 | Health, limits, run retrieval, or artifact download succeeded |
| 401 | Missing or invalid configured API key |
| 404 | Run or artifact does not exist |
| 413 | Request or DEM upload exceeds the size limit |
| 415 | Upload filename is not a CSV file |
| 422 | Invalid input, unsupported DEM, workload rejection, or engine validation failure |
| 429 | Simulation concurrency slots are full |
| 500 | Unexpected service error or invalid engine output |
| 503 | C++ engine binary is unavailable |
| 504 | Simulation exceeded the execution timeout |

FastAPI returns structured validation errors for invalid form values. Avoid exposing raw engine diagnostics to end users in public deployments; the API limits diagnostic detail and logs the server-side error.
