# FLOOD implementation plan

## Definition of done

- [x] Inspect the original repository, default branch, source, history, issues, pull requests, and CI.
- [x] Preserve the original state in both the backup-before-agent branch and tag.
- [x] Implement the C++17 grid-based flood propagation engine.
- [x] Validate DEM structure, physical parameters, numeric ranges, cell counts, time steps, total cell-step work, and time-series allocation.
- [x] Account for precipitation, infiltration, boundary outflow, and stored water.
- [x] Produce final depth and water-surface CSVs plus versioned JSON output with full parameter and unit metadata.
- [x] Add automated tests for normal operation, routing, drainage, malformed inputs, CRLF DEMs, workload guards, JSON metadata, and water balance.
- [x] Add cross-platform CI with strict warnings, Python syntax checks, and documented sample execution.
- [x] Pass the complete Ubuntu, Windows, and macOS 15 Intel CI matrix.
- [x] Verify a clean GitHub Actions checkout builds, tests, and runs the documented sample on all three platforms.
- [x] Complete README, CHANGELOG, .env.example, .gitignore, editor settings, and project tracking documentation.
- [x] Publish the v1.0.0 source release after successful full CI.
- [x] Verify the backup-before-agent and v1.0.0 tags point to their intended immutable commits.

## Delivered milestones

### P0: Recovery and baseline

The original default-branch commit was `9a6e4305453676f5cdbcac01a5d6ee88f36c85fe`. It is preserved by the `backup-before-agent` branch and tag. The starting code was a placeholder CMake target, Python stub, and minimal README, with no tests or CI.

### P1: Core simulation

Implemented a dependency-free C++17 regular-grid model with strict DEM CSV parsing, uniform rainfall, constant infiltration, conservative orthogonal-neighbour surface routing, optional boundary drainage, and water-volume accounting.

### P2: Usability and reproducibility

Added the command-line interface, Python CMake launcher, six-by-six sample grid, final depth/water-surface outputs, and a versioned JSON report that records model/schema version, units, every runtime parameter, mass balance, final state, and time series.

### P3: Validation and automation

Added eight integration tests, workload and allocation guards, CRLF input handling, GCC/Clang/MSVC strict warning treatment, pinned Node 24 GitHub Actions, Dependabot, CI concurrency and timeout controls, and Ubuntu/Windows/macOS 15 Intel matrix execution.

### P4: Release and verification

GitHub Actions run #18 completed successfully on all three platforms, including the README-driven sample run. The release workflow completed successfully and published FLOOD v1.0.0. Both required tags were independently verified through the GitHub API.

## Model boundaries

This is an exploratory, regular-grid rainfall/infiltration/surface-routing model. It is not calibrated or validated for operational flood forecasts. It does not currently model spatial rainfall, spatial soil properties, river inflows, drainage networks, buildings, culverts, momentum, backwater, groundwater, evaporation, sediment, or geospatial coordinate systems. Site-specific use requires appropriate data, calibration, independent validation, uncertainty analysis, and qualified professional review.

## Technical decisions

- Keep C++17 and CMake as the primary build system.
- Keep runtime dependencies at zero; Python standard library is used only for the launcher and integration tests.
- Use closed boundaries by default; edge drainage is explicit and opt-in.
- Reject malformed or over-budget input rather than silently truncating work.
- Keep the backup and version tags immutable. The v1.0.0 tag points to the fully tested source commit `0d3d3cf98a0672388967b94b9add9184f462b36f`; later commits only completed release automation and tracking documentation.
- Do not add a hosted deployment target, new paid services, or a license.

## Outstanding limitations

- A direct clone from the model execution container was blocked by DNS resolution. GitHub Actions performed a fresh checkout from GitHub and independently completed configuration, strict build, tests, and the README-driven sample on Ubuntu, Windows, and macOS 15 Intel.
- No real-world DEM, rainfall observations, calibration dataset, or independent hydrological validation dataset was supplied. The model remains exploratory, not operational.
- The application is a command-line tool and has no hosted service to deploy.
