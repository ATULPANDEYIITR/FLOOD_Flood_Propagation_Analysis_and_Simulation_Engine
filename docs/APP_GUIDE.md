# FLOOD Simulation Studio

FLOOD Simulation Studio is a browser-based interface and HTTP API around the existing C++17 numerical engine. The C++ engine remains the source of truth for rainfall, infiltration, surface routing, edge drainage, and water-volume accounting.

## What the application provides

- Responsive browser dashboard for simulation configuration.
- CSV elevation-grid upload and validation.
- Configurable rainfall, duration, maximum time step, cell size, infiltration, routing, drainage, flood threshold, and report sampling.
- Bounded execution with request-size, grid-size, cell-step, time-series, concurrency, and runtime limits.
- Final-depth heatmap preview and water-volume time-series chart.
- Downloadable full-resolution depth grid, water-surface grid, and JSON report.
- REST API and generated OpenAPI documentation.
- Persistent run directories that survive application restarts when the data volume is retained.

## Requirements

- CMake 3.20 or newer.
- A C++17 compiler.
- Python 3.11 or newer for the web application.
- Python packages from `requirements-app.txt`.
- Python 3.10 or newer remains sufficient for the original C++ build launcher and CLI tests.
- Docker Engine and the Docker Compose plugin for container deployment.

## Run locally

Build the C++ application:

```bash
cmake -S . -B build -DBUILD_TESTING=ON
cmake --build build --config Release --parallel
```

Create and activate a Python virtual environment, then install the application dependencies:

```bash
python -m venv .venv
```

Linux/macOS:

```bash
source .venv/bin/activate
python -m pip install -r requirements-app.txt
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-app.txt
$env:FLOOD_SIMULATOR_BIN = (Resolve-Path .\build\Release\flood_simulator.exe).Path
```

For a single-configuration generator on Windows, the binary may instead be at `build\flood_simulator.exe`. On Linux/macOS, the default path is `build/flood_simulator`.

Start the application:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

For local use, API authentication is disabled unless `FLOOD_API_KEY` is set. Do not bind an unauthenticated instance to a public interface.
The web service also validates the HTTP Host header. For a reverse-proxy hostname, add that hostname to `FLOOD_ALLOWED_HOSTS` in the deployment environment.

## Run with Docker Compose

Copy the example environment file and generate a high-entropy API key:

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Set the generated value for `FLOOD_API_KEY` in `.env`, then build and start the service:

```bash
docker compose build
docker compose up -d
docker compose ps
docker compose logs -f flood
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) and enter the API key in the dashboard's API key field. The container binds only to the host loopback interface. It runs as an unprivileged user, drops Linux capabilities, uses a read-only root filesystem, and writes simulation runs to a named persistent volume.

Stop the service without deleting simulation data:

```bash
docker compose down
```

To delete the persistent simulation volume, explicitly run:

```bash
docker volume rm flood-simulation-data
```

That command permanently deletes saved run results. Back up the volume before removing it.

## Dashboard workflow

1. Upload a headerless rectangular CSV elevation grid. Every value must be finite and represent metres.
2. Set rainfall, duration, time step, cell size, and infiltration.
3. Open advanced settings to configure the simplified surface-routing coefficient, boundary drainage, flood threshold, and time-series sampling interval.
4. Enter the API key when server authentication is enabled.
5. Run the simulation. The application validates the request and invokes the C++ engine.
6. Review maximum depth, flooded-cell count, stored volume, numerical balance residual, depth heatmap and time series.
7. Download the full-resolution CSV grids or JSON summary.

For large grids, the dashboard preview is downsampled to at most 120 by 120 cells using the maximum depth in each preview region. The downloaded CSV retains all cells.
Long dashboard time series are reduced to at most 1,000 points while preserving the first and final observations. The downloadable `summary.json` contains the full engine-generated series.

## Operational limits

The API deliberately enforces conservative limits before invoking the engine:

| Limit | Value |
|---|---:|
| Uploaded DEM | 25 MiB |
| Terrain cells | 1,000,000 |
| Time steps | 1,000,000 |
| Cell-step work | 50,000,000 |
| Time-series records | 250,000 |
| Concurrent simulations per process | 2 |
| Queue wait for a slot | 5 seconds |
| Engine execution timeout | 180 seconds |
| Dashboard preview | 120 × 120 cells |

The C++ engine validates its own limits again. The API does not bypass or weaken those checks.

## Persistent data

Each successful simulation is stored under `FLOOD_DATA_DIR/<run-id>/`:

- `elevation.csv`: uploaded input grid.
- `results/depth_final.csv`: final water-depth values.
- `results/water_surface_final.csv`: final water-surface elevations.
- `results/summary.json`: engine report and time series.
- `manifest.json`: run metadata and bounded visualization preview.

Run IDs are random UUID values. Artifact routes accept only a fixed allowlist of filenames. Do not place unrelated files in the application data directory.

## Model scope and intended use

This is a simplified regular-grid rainfall, infiltration and surface-routing model. It does not model spatial rainfall, soil layers, river inflows, engineered drainage networks, culverts, buildings, momentum, backwater, groundwater, evaporation, sediment, or geospatial coordinate systems.

It is not calibrated or validated for operational flood forecasts. Never use its results as the sole basis for emergency warnings, evacuation, public safety, engineering design, insurance decisions, or land-use approvals. Site-specific use requires appropriate terrain and boundary data, calibration, independent validation, uncertainty analysis, and qualified flood-risk review.
