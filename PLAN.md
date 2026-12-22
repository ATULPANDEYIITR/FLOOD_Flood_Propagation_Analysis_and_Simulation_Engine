# FLOOD implementation plan

## Definition of done

- [x] Inspect the initial repository, default branch, code, history, issues, and available CI configuration.
- [x] Preserve the starting commit in a dedicated backup branch.
- [ ] Implement a documented flood-propagation model aligned with the repository name and existing C++17 build setup.
- [ ] Validate DEM structure, physical parameters, numeric ranges, and computational limits.
- [ ] Account for precipitation, infiltration, boundary outflow, and stored water.
- [ ] Produce deterministic, documented CSV and JSON outputs.
- [ ] Add automated tests for normal operation, edge cases, invalid inputs, and mass conservation.
- [ ] Add cross-platform continuous integration for build and tests.
- [ ] Document scope, assumptions, limitations, setup, run options, outputs, testing, configuration, and troubleshooting.
- [ ] Keep changelog and progress records current; provide an evidence-based verification report.

## Prioritized milestones

### P0: Recoverability and baseline

Record the original default-branch commit and preserve it before edits. Baseline: two placeholder commits, a CMake target that prints a message, a Python stub, no tests, no workflows, and no simulation documentation.

### P1: Core simulation

Implement a C++17 grid engine with strict CSV parsing, validated runtime parameters, rainfall and infiltration, conservative neighbour routing, optional boundary drainage, and a water-volume balance. Keep the model deterministic and dependency-free.

### P2: Usability and outputs

Add a clear CLI, a Python build launcher, a sample elevation grid, stable CSV/JSON outputs, and a complete README with explicit model limitations.

### P3: Quality and automation

Add repeatable integration tests, compiler warnings, CMake/CTest support, and Ubuntu/macOS/Windows CI.

### P4: Verification and release readiness

Build and test from a clean local source copy, inspect repository changes, check for accidental secrets, update the changelog and progress log, and verify the pushed default-branch state. Create a version tag only if the available GitHub write interface supports tag creation.

## Design decisions

- Retain C++17 and CMake as the primary implementation because they already define the repository's build system.
- Keep the runtime free of external dependencies; use Python's standard library only for the launcher and integration tests.
- Treat the engine as an exploratory, regular-grid model. Do not claim GIS, river-network, calibrated hydraulic, or emergency-warning capability without source data and validation evidence.
- Use closed grid boundaries by default. Boundary drainage is explicit and opt-in.
- Reject malformed DEMs, non-finite parameters, and simulations exceeding documented size/time limits rather than silently truncating data.
- Preserve the repository's public visibility and do not add a license or external service.
