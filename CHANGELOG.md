# Changelog

All notable changes to HECS are documented here.

## [1.0.0] - 2026-12-23

### Added

- Discrete-time emergency capacity simulation with reproducible stochastic arrivals.
- Acuity-prioritised ED queues, treatment bay and staffing constraints, admissions and boarding.
- Throughput, waiting-time, occupancy and resource-utilisation reporting.
- Optional CSV time-series output.
- C++ unit tests, CMake install support and GitHub Actions CI.
- Setup, operation, model-assumption and troubleshooting documentation.

### Changed

- Replaced the starter-only C++ and Python entry points with a maintained C++17 simulator. The redundant Python print-only stub was removed.
