# Changelog

All notable changes to this project are documented here.

## [Unreleased]

### Added

- Responsive FLOOD Simulation Studio dashboard with CSV DEM upload, simulation controls, final-depth heatmap preview, water-volume time-series chart, and output downloads.
- Versioned FastAPI service for bounded simulation execution, persistent run manifests, health checks, limits discovery, and allowlisted artifact downloads.
- Optional API-key enforcement, request-size and DEM validation, work/concurrency/time limits, and restrictive browser security headers.
- Multi-stage non-root Docker image and hardened Docker Compose deployment with a persistent data volume, read-only root filesystem, dropped capabilities, and resource limits.
- Bounded dashboard response time series with preserved endpoints while retaining full-resolution engine JSON artifacts.
- Application, API, deployment, and security documentation plus HTTP integration and container smoke tests.

### Fixed

- Reject non-finite workload estimates before attempting integer conversion or invoking the engine.
### Fixed

- Parse command-line and DEM numeric values with the classic locale, and serialize CSV/JSON numbers with a decimal point regardless of the host locale.
- Derive the CLI and JSON model version from the CMake project version to prevent version drift.

### Tests

- Cover non-finite DEM values, comma-decimal rejection, and rainfall applied during a shorter final time step.

## [1.0.0] - 2026-12-22

### Added

- C++17 grid-based flood propagation simulation with uniform rainfall, infiltration, conservative surface routing, and optional edge drainage.
- Strict elevation CSV parsing (including CRLF line endings), runtime input validation, a 50-million cell-step work budget, and bounded time-series allocation.
- Final water-depth and water-surface CSV files plus a versioned, self-describing JSON summary with every runtime parameter, units, water balance, and time series.
- Python standard-library build launcher and integration tests.
- Sample elevation grid, CMake/CTest integration, cross-platform GitHub Actions CI, and tests for workload/time-series guards.
- Project plan, progress log, versioned reproducibility metadata, strict cross-platform CI quality gates, release automation, model scope, setup, usage, and troubleshooting documentation.

### Changed

- Replaced the initialization-only C++ and Python stubs with a working simulation application and build launcher.
- Expanded .gitignore for local build and simulation output directories.

### Notes

- The model is exploratory and is not a calibrated or validated operational flood-risk tool.
- No license, repository visibility, paid service, or external production resource was changed.

### Release

- Published the source release as [FLOOD v1.0.0](https://github.com/ATULPANDEYIITR/FLOOD_Flood_Propagation_Analysis_and_Simulation_Engine/releases/tag/v1.0.0) after the complete Ubuntu, Windows, and macOS 15 Intel CI matrix passed.
- Created and verified the immutable backup-before-agent tag at the original starting commit.
