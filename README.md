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
- Locale-independent numeric input/output, CMake-sourced application versioning, bounded grid/time-series sizes, Python standard-library integration tests, and cross-platform GitHub Actions CI.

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
- Python 3.10 or newer for the main.py launcher and integration tests. The simulator binary itself does not require Python.

No third-party C++ or Python packages are required.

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

The integration suite exercises CLI help/version handling, missing and malformed inputs, locale-independent decimal parsing, CRLF-formatted DEMs, workload and output-size limits, rainfall/infiltration accounting, the shorter final time step, downslope routing, boundary drainage, generated outputs, and water-volume conservation. CI also runs the documented sample through the Python launcher on each platform. Tests use only Python's standard library.

## Architecture

    include/flood/simulator.hpp   Public simulation data structures and API
    src/simulator.cpp             DEM parsing, input validation, simulation, output writing
    main.cpp                      Command-line interface and process exit handling
    main.py                       CMake build-and-run convenience launcher
    examples/elevation.csv        Small sample elevation grid
    tests/test_cli.py              CLI integration tests
    .github/workflows/ci.yml       Ubuntu, macOS, and Windows build/test workflow

## Configuration and environment

The application does not need credentials, network access, or environment variables. All simulation settings are supplied as command-line arguments. **.env.example** is provided to make this explicit; do not place secrets in repository files.

## CI and deployment

GitHub Actions configures, builds, and tests the project on Ubuntu, macOS, and Windows for pushes to **main**, pull requests targeting **main**, and manual workflow dispatches. After a successful full CI run triggered by a push to **main**, a separate, write-scoped release workflow creates the **backup-before-agent** tag at the preserved starting commit and publishes the **v1.0.0** source release. The published source release is available at [FLOOD v1.0.0](https://github.com/ATULPANDEYIITR/FLOOD_Flood_Propagation_Analysis_and_Simulation_Engine/releases/tag/v1.0.0). Pull-request runs cannot publish releases. The repository is a command-line simulation tool and does not include a hosted service or production deployment target. Release binaries can be produced by building the **flood_simulator** CMake target on the target operating system.

## Troubleshooting

- **CMake is not found:** Install CMake 3.20 or newer and ensure it is on **PATH**.
- **No C++ compiler is found:** Install a C++17 toolchain and rerun CMake configuration.
- **The launcher cannot find the executable:** Run **python main.py** without **--skip-build**, or build with the commands above.
- **The DEM cannot be read:** Check the path, CSV delimiters, row widths, and that every elevation is a finite number.
- **The simulation rejects its size:** Increase the time step, reduce duration, or use a smaller grid so the documented safety limits are respected.
- **The results appear unrealistic:** Confirm the elevation units, cell size, rainfall units, infiltration assumptions, routing rate, edge condition, and time step. The model is simplified and requires calibration and validation for any site-specific use.

## License

No license has been added or changed by this project update. All rights remain with the repository owner unless a license is supplied separately.
