# FLOOD: Flood Propagation Analysis and Simulation Engine

FLOOD is a C++17 command-line application for reproducible, exploratory flood propagation simulations on small, regular elevation grids. It applies spatially uniform rainfall, a constant infiltration capacity, conservative neighbour-to-neighbour surface-water routing, and optional drainage at the outer grid boundary.

> **Model limitation:** This repository implements a simplified grid-based model for learning, prototyping, and exploratory analysis. It is not a calibrated hydrological or hydraulic model and must not be used on its own for emergency decisions, public warnings, land-use approvals, or engineering design. Operational use requires appropriate terrain and boundary data, calibration, independent validation, uncertainty analysis, and review by qualified flood-risk professionals.

## Features

- C++17 simulation engine with a small, dependency-free runtime.
- Rectangular CSV digital elevation model (DEM) input, with elevations in metres.
- Configurable uniform rainfall, infiltration capacity, time step, duration, cell size, and flood-depth threshold.
- Conservative routing between adjacent cells based on differences in water-surface elevation.
- Closed grid edges by default, with optional explicit edge drainage.
- Water-volume accounting for precipitation, infiltration, boundary outflow, and stored water.
- Final water-depth and water-surface grids plus a machine-readable JSON summary and sampled time series.
- Locale-independent numeric input/output, CMake-sourced application versioning, bounded grid/time-series sizes, Python standard-library tests, and cross-platform GitHub Actions CI.
- Optional FastAPI web application with a responsive dashboard, validated DEM uploads, simulation API, heatmap preview, time-series chart, and downloadable artifacts.
- Self-hosted Docker deployment with a multi-stage image, non-root runtime, API-key protection, resource limits, and persistent simulation storage.

## Model and assumptions

The model uses a regular grid of square cells. Each cell stores a ground elevation and a water depth. The water-surface elevation is their sum.

At each time step:

1. Uniform rainfall is added to every cell.
2. Infiltration removes water up to the configured constant infiltration capacity.
3. Water is routed from a cell with a higher water-surface elevation to each lower orthogonal neighbour. The routing coefficient and time step limit the proposed transfer; total outgoing flow from a cell is capped at the water available in that cell.
4. If edge drainage is enabled, boundary cells can discharge a configured fraction of their remaining water outside the grid.
5. The engine records summary metrics at the configured sampling interval.

The simulation starts with a dry surface. Internal routing conserves water. The reported volume balance is:

    precipitation = infiltration + boundary outflow + final stored water + numerical balance error

The routing coefficient is a simplified model parameter, not a Manning roughness value or a physically calibrated discharge coefficient. Its effect depends on the selected time step and grid resolution.

The model does **not** currently represent spatially varying rainfall, soil layers or changing infiltration, river inflows, drainage networks, buildings, culverts, momentum, backwater effects, groundwater, evaporation, sediment, or geospatial coordinate systems. Every DEM value must be a finite numeric elevation in metres; NoData cells and CSV headers are not supported.

## Requirements

- CMake 3.20 or newer.
- A C++17 compiler (GCC, Clang, or MSVC).
- Python 3.10 or newer for the original main.py launcher and C++ CLI integration tests. The simulator binary itself does not require Python.
- Python 3.11 or newer for the optional web application.
- Docker Engine and the Docker Compose plugin for container deployment.

The C++ engine and standalone CLI have no third-party runtime dependencies. The web application dependencies are pinned in requirements-app.txt.

## Build

### Linux and macOS

~~~bash
cmake -S . -B build -DBUILD_TESTING=ON
cmake --build build --config Release --parallel
~~~

### Windows PowerShell

~~~powershell
cmake -S . -B build -DBUILD_TESTING=ON
cmake --build build --config Release --parallel
~~~

The executable is named **flood_simulator** (or **flood_simulator.exe** on Windows). Multi-configuration generators place it in a configuration subdirectory such as **build/Release**.

## Run a simulation

A six-by-six sample elevation grid is provided at **examples/elevation.csv**. It contains elevations in metres and no header row.

Run through the Python launcher, which configures and builds the C++ application before forwarding the remaining arguments:

~~~bash
python3 main.py --dem examples/elevation.csv --rainfall-mm-per-hour 35 --duration-hours 2 --time-step-seconds 60 --cell-size-m 30 --infiltration-mm-per-hour 3 --output-dir output
~~~

Or run the compiled binary directly:

~~~bash
./build/flood_simulator --dem examples/elevation.csv --rainfall-mm-per-hour 35 --duration-hours 2 --time-step-seconds 60 --cell-size-m 30 --infiltration-mm-per-hour 3 --output-dir output
~~~

On Windows, use **build/Release/flood_simulator.exe** when using a Visual Studio generator. Run **flood_simulator --help** for all options and defaults. The launcher also accepts **--build-dir DIR** to select a build directory and **--skip-build** to use an executable that has already been built.

### Command-line options

| Option | Default | Meaning |
|---|---:|---|
| **--dem FILE** | Required | Rectangular elevation CSV; values are metres |
| **--output-dir DIR** | **output** | Directory for generated results |
| **--rainfall-mm-per-hour VALUE** | **50** | Uniform rainfall intensity |
| **--duration-hours VALUE** | **1** | Total simulation duration |
| **--time-step-seconds VALUE** | **60** | Maximum step duration; the final step may be shorter |
| **--cell-size-m VALUE** | **30** | Width of each square grid cell |
| **--infiltration-mm-per-hour VALUE** | **0** | Constant infiltration capacity |
| **--routing-rate-per-second VALUE** | **0.005** | Simplified surface-routing coefficient |
| **--edge-drainage-rate-per-second VALUE** | **0** | Boundary drainage coefficient; zero means closed edges |
| **--flood-depth-threshold-m VALUE** | **0.1** | Depth at or above which a cell is counted as flooded |
| **--output-interval-steps COUNT** | **10** | Sampling interval for summary time-series records |

Rainfall and infiltration are uniform over the whole grid. Negative, non-finite, or out-of-range inputs are rejected. The supported limits are one million terrain cells, one million time steps, 50,000,000 cell-step updates per simulation, 250,000 total time-series records (including the initial record), and parameter values no greater than 1,000,000 in their respective units. DEM elevations must be within +/-1,000,000 metres.

### DEM CSV format

- One row per grid row and one comma-separated elevation per cell.
- No header, index column, quotation marks, or NoData token.
- All rows must have the same non-zero number of values.
- Values may be negative, but must be finite numbers in metres.
- The grid is assumed to use a uniform square cell size supplied by **--cell-size-m**.

Example:

~~~csv
140,138,136
138,136,134
136,134,132
~~~

## Outputs

The output directory contains:

| File | Contents |
|---|---|
| **depth_final.csv** | Final water depth per cell, in metres |
| **water_surface_final.csv** | Ground elevation plus final water depth, in metres |
| **summary.json** | Model settings, water-volume balance, final state, and sampled time series |

The output files are replaced when a later simulation writes to the same output directory. Keep a separate output directory when previous results must be retained.

The **summary.json** file includes model and schema versions, units, every command-line simulation parameter, the water-volume balance, final metrics, and sampled time series. Its mass-balance section reports precipitation, infiltration, boundary outflow, final stored water, and the residual error in cubic metres. A non-zero residual can arise from floating-point rounding; large residuals should be treated as a failed simulation result and investigated.

## Tests

Configure and build with testing enabled, then run:

~~~bash
ctest --test-dir build --build-config Release --output-on-failure
~~~

The C++ CLI integration suite exercises help/version handling, missing and malformed inputs, locale-independent decimal parsing, CRLF-formatted DEMs, workload and output-size limits, rainfall/infiltration accounting, the shorter final time step, downslope routing, boundary drainage, generated outputs, and water-volume conservation. The web API suite exercises health and security headers, API-key enforcement, DEM validation, workload rejection, actual engine invocation, persisted manifests, and artifact downloads. CI also runs the documented sample through the Python launcher on each platform and builds/smoke-tests the Docker image on Ubuntu.

Run the web tests after building the C++ executable and installing their test dependencies:

~~~bash
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -p "test_web.py" -v
~~~

## Architecture

    include/flood/simulator.hpp   Public simulation data structures and API
    src/simulator.cpp             DEM parsing, input validation, simulation, output writing
    main.cpp                      Command-line interface and process exit handling
    main.py                       CMake build-and-run convenience launcher
    examples/elevation.csv        Small sample elevation grid
    tests/test_cli.py              C++ CLI integration tests
    tests/test_web.py              Web API and engine integration tests
    app/main.py                    FastAPI application, validation, execution and artifact API
    app/static/                    Responsive dashboard, heatmap and time-series visualisation
    Dockerfile                     Multi-stage production container
    compose.yaml                   Hardened self-hosted deployment
    docs/                          Application, API, deployment and security guides
    .github/workflows/ci.yml       Cross-platform builds, tests and container smoke test

## Configuration and environment

The standalone C++ simulator does not need credentials or network access. The web application reads **FLOOD_API_KEY** and optional data/binary paths from its environment. Docker Compose requires a unique high-entropy API key from the local, ignored **.env** file. Generate one with **python -c "import secrets; print(secrets.token_urlsafe(48))"** and copy the structure from **.env.example**. Never commit a populated **.env** file.

## CI and deployment

GitHub Actions configures, builds, and tests the project on Ubuntu, macOS, and Windows for pushes to **main**, pull requests targeting **main**, and manual workflow dispatches. It also runs the web API integration tests and builds/smoke-tests the production Docker image on Ubuntu. After a successful full CI run triggered by a push to **main**, a separate, write-scoped release workflow manages the **backup-before-agent** tag and the published **v1.0.0** source release. Pull-request runs cannot publish releases. The release is available at [FLOOD v1.0.0](https://github.com/ATULPANDEYIITR/FLOOD_Flood_Propagation_Analysis_and_Simulation_Engine/releases/tag/v1.0.0).

### Browser application and deployment

The optional browser dashboard and versioned HTTP API can be run locally or in Docker. For local app and API setup, see [docs/APP_GUIDE.md](docs/APP_GUIDE.md). The production deployment and operations runbook is [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). Endpoint details are in [docs/API.md](docs/API.md), and deployment security controls are in [docs/SECURITY.md](docs/SECURITY.md).

Quick container deployment:

~~~bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
# Paste the generated value into FLOOD_API_KEY in .env.
docker compose build
docker compose up -d
docker compose ps
~~~

Open **http://127.0.0.1:8000** and enter the API key in the dashboard. The supplied Compose configuration binds only to host loopback, stores simulation runs in the persistent **flood-simulation-data** volume, runs the application as a non-root user, drops Linux capabilities, uses a read-only root filesystem, and limits container resources. It does not include a public TLS endpoint. For remote use, place an HTTPS reverse proxy or managed TLS load balancer in front of the service and configure request-size limits, rate limiting, monitoring, backups, and access controls. A sample Caddy configuration is provided at **deploy/Caddyfile.example**.

The web app uses a synchronous simulation request, so the browser remains in a processing state until the C++ job finishes. API and engine limits bound the cost of each request. The dashboard preview is capped at 120 × 120 cells; exported CSVs retain full resolution.

## Troubleshooting

- **CMake is not found:** Install CMake 3.20 or newer and ensure it is on **PATH**.
- **No C++ compiler is found:** Install a C++17 toolchain and rerun CMake configuration.
- **The launcher cannot find the executable:** Run **python main.py** without **--skip-build**, or build with the commands above.
- **The DEM cannot be read:** Check the path, CSV delimiters, row widths, and that every elevation is a finite number.
- **The simulation rejects its size:** Increase the time step, reduce duration, or use a smaller grid so the documented safety limits are respected.
- **The results appear unrealistic:** Confirm the elevation units, cell size, rainfall units, infiltration assumptions, routing rate, edge condition, and time step. The model is simplified and requires calibration and validation for any site-specific use.

## License

No license has been added or changed by this project update. All rights remain with the repository owner unless a license is supplied separately.
