# Changelog

All notable changes to this project are documented here.

## [1.0.0] - Unreleased

### Added

- C++17 grid-based flood propagation simulation with uniform rainfall, infiltration, conservative surface routing, and optional edge drainage.
- Strict elevation CSV parsing, runtime input validation, and bounded simulation sizes.
- Final water-depth and water-surface CSV files plus water-balance and time-series JSON output.
- Python standard-library build launcher and integration tests.
- Sample elevation grid, CMake/CTest integration, and cross-platform GitHub Actions CI.
- Project plan, progress log, model scope, setup, usage, and troubleshooting documentation.

### Changed

- Replaced the initialization-only C++ and Python stubs with a working simulation application and build launcher.
- Expanded .gitignore for local build and simulation output directories.

### Notes

- The model is exploratory and is not a calibrated or validated operational flood-risk tool.
- No license, repository visibility, paid service, or external production resource was changed.
