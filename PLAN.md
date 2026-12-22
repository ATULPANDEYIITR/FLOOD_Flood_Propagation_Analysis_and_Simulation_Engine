# FLOOD implementation plan

## Definition of done

- [x] Inspect the initial repository, default branch, code, history, issues, and available CI configuration.
- [x] Preserve the starting commit in the backup-before-agent recovery branch.
- [x] Implement a documented flood-propagation model aligned with the repository name and existing C++17 build setup.
- [x] Validate DEM structure, physical parameters, numeric ranges, total cell-step work, and time-series allocation limits.
- [x] Account for precipitation, infiltration, boundary outflow, and stored water.
- [x] Produce deterministic, documented CSV and versioned JSON outputs that preserve all runtime parameters and units.
- [x] Add automated tests for normal operation, edge cases, invalid inputs, and mass conservation.
- [x] Add cross-platform continuous integration with pinned Node 24 actions, credentials disabled after checkout, strict compiler warnings, Python syntax checks, concurrency cancellation, and bounded job timeouts.
- [x] Document scope, assumptions, limitations, setup, run options, outputs, testing, configuration, and troubleshooting.
- [x] Run the documented sample through the Python launcher in each clean CI checkout.
- [x] Keep changelog and progress records current.
- [ ] Confirm completion of the latest remote CI matrix; Ubuntu and Windows passed, macOS remained queued at the last check.
- [ ] Complete a fresh network clone/build/test; the runtime cannot resolve github.com.
- [ ] Verify that the CI-gated release workflow publishes the v1.0.0 GitHub Release through the Releases API after the full main-branch matrix succeeds. The backup and version tags have been created and checked; the version tag is anchored to the immutable, fully tested source commit.

## Prioritized milestones

### P0: Recoverability and baseline

Recorded the original default-branch commit and preserved it before edits. Baseline: two placeholder commits, a CMake target that printed a message, a Python stub, no tests, no workflows, and no simulation documentation.

### P1: Core simulation

Implemented a C++17 grid engine with strict CSV parsing, validated runtime parameters, rainfall and infiltration, conservative neighbour routing, optional boundary drainage, and a water-volume balance. The runtime has no third-party dependencies.

### P2: Usability and outputs

Added a CLI, Python build launcher, sample elevation grid, final depth and water-surface CSVs, JSON metrics, and a complete README with explicit model limitations.

### P3: Quality and automation

Added integration tests, compiler warnings, CMake/CTest support, and Ubuntu/macOS 15 Intel/Windows CI. Ubuntu and Windows jobs in Actions run #4 passed; macOS was still queued at the last check.

### P4: Verification and release readiness

Built and tested a clean local source copy with GCC and Clang, repeated tests with AddressSanitizer and UndefinedBehaviorSanitizer and -Werror, checked sample outputs, reviewed whitespace, and scanned for common credential patterns. Remote CI is partially verified. The CI runner performs a fresh GitHub checkout. The release workflow now creates the two requested tags after the full main-branch CI matrix succeeds.

## Design decisions

- Retain C++17 and CMake as the primary implementation because they already define the repository's build system.
- Keep the runtime free of external dependencies; use Python's standard library only for the launcher and integration tests.
- Treat the engine as an exploratory, regular-grid model. Do not claim GIS, river-network, calibrated hydraulic, or emergency-warning capability without source data and validation evidence.
- Use closed grid boundaries by default. Boundary drainage is explicit and opt-in.
- Reject malformed DEMs, non-finite parameters, excessive cell-step work, and excessive time-series allocation rather than silently truncating data.
- Preserve the repository's public visibility and do not add a license or external service.
