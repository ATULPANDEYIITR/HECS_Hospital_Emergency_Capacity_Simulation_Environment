# Changelog

All notable changes to HECS are documented here.

## [1.6.0] - 2026-12-26

### Added

- Named-user authentication with salted PBKDF2 password hashes, first-login password changes, account lockout and eight-hour server-side sessions.
- Server-enforced administrator, investigator, reviewer and viewer role permissions, including investigator ownership/assignment scoping.
- CSRF token validation, same-origin mutation checks, secure cookie options, account/session revocation and last-active-administrator protection.
- PostgreSQL 16 schema migrations for users, sessions, investigation cases, append-only application case events and case-linked simulation runs.
- Case register UI, case creation, scoped detail/update workflows, review notes and persisted simulation execution from a case.
- Separate authenticated application entry point; retained the existing direct Python launcher as local-only, unauthenticated mode.
- PostgreSQL integration tests, authentication/RBAC tests and Docker Compose login, CSRF and case-persistence smoke coverage.

### Security and deployment

- Compose deployment starts PostgreSQL and the authenticated application with a persistent database volume and a separate non-superuser application database role.
- Added environment-template bootstrap configuration; no bootstrap credentials are embedded in source or image.
- Documented that investigation records are operational metadata, not patient charts, and that TLS termination, secret management, backups and independent review are required for shared deployment.


## [1.5.0] - 2026-12-26

### Added

- Versioned JSON output for single-run and Monte Carlo CLI execution, including scenario provenance, estimates, first-replication timeline and explicit limitations.
- Optional local browser dashboard backed by the existing C++ engine, with validated scenario inputs, operational metrics, timeline charts, one-parameter sensitivity comparisons and JSON/CSV downloads.
- Standard-library Python HTTP service with request limits, duplicate-key rejection, loopback Host and Origin checks, static path allowlisting and simulator timeouts.
- Multi-stage non-root Docker image, loopback-only Compose deployment, health check and Windows PowerShell launch script.
- C++ JSON output contract tests, Python HTTP integration tests and Docker image smoke validation in CI.

### Changed

- Set the CMake project version to 1.5.0.
- Expanded README, developer and deployment documentation for the optional application interface and safe local deployment.


## [1.4.0] - 2026-12-26

### Fixed

- Handle zero expected arrivals without constructing a Poisson distribution with an invalid zero mean. This preserves zero-demand runs on assertion-enabled standard-library implementations.

### Added

- Acuity-specific FIFO waiting queues with a regression test proving that resource-infeasible critical patients do not block feasible urgent patients.
- Optional capture of the first Monte Carlo replication for time-series export.
- Sanitizer-enabled CMake configuration and a GCC AddressSanitizer/UndefinedBehaviorSanitizer CI job.
- Developer documentation for architecture, invariants, testing and model governance.

### Changed

- Replaced repeated full waiting-queue sorting and vector erasure with constant-time per-class queue operations and a bounded three-queue scheduling check.
- Reused the first Monte Carlo replication for `--csv`, eliminating the redundant full simulation previously run after Monte Carlo analysis.
- Disabled compiler-specific language extensions for the C++17 build.

## [1.3.0] - 2026-12-23

### Added

- Repeatable Monte Carlo runs with consecutive 32-bit seeds and explicit replication limits.
- Run-level means, sample standard deviations and approximate two-sided 95% Student-t intervals for operational metrics.
- Regression tests for seed reproducibility, seed wraparound, interval bounds and invalid replication counts.
- Separate Monte Carlo summary CSV export with a CMake script that validates its header, metric rows and replication/seed provenance.
- CLI Monte Carlo smoke test and invalid replication-count test.

### Changed

- Retained the existing single-run behaviour as the default with `--replications 1`.
- Documented that multi-run CSV output contains only the first replication's timeline.

## [1.2.0] - 2026-12-23

### Added

- Flat and normalised diurnal hourly patient arrival profiles.
- Hour-boundary-aware Poisson sampling, even when the configured simulation step does not divide an hour.
- Effective expected arrival rate in each simulation timeline row and CSV export.
- Tests for flat-profile constancy, daily normalisation, 24-hour periodicity, deterministic runs, invalid profile inputs and integrated expected-volume preservation.
- CSV expected-arrival rates written with 12 significant digits.

### Fixed

- Prevented a simulation step from spanning multiple hourly arrival-rate regimes.

### Maintenance

- Upgraded `actions/checkout` from v4 to v7 to use the current Node.js 24 action runtime and avoid the hosted-runner Node.js 20 deprecation warning.

## [1.1.0] - 2026-12-23

### Added

- Command-line controls for critical, urgent and standard patient shares.
- Command-line controls for acuity-specific inpatient admission probabilities.
- Run summaries that print the scenario assumptions used for each simulation.
- Separate inpatient discharge counts and patient-flow conservation checks.
- GCC and Clang CI matrix for every push and pull request targeting `main`.
- Regression coverage for maximum supported inpatient capacity and horizon.
- CLI tests for custom acuity configuration and invalid probability mixes.

### Fixed

- Prevented signed integer overflow in the inpatient-bed capacity-minutes calculation.
- Added timeline checks to verify ED bay, nursing, physician and inpatient capacity constraints.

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
