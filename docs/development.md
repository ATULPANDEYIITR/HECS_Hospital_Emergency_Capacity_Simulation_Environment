# Developer guide

## Project structure

- `main.cpp`: command-line parsing, human-readable reporting and CSV writers.
- `include/hecs/simulator.hpp`: public configuration and result types plus simulation APIs.
- `src/simulator.cpp`: discrete-time event processing, patient flow, resource accounting and acuity queues.
- `src/monte_carlo.cpp`: independent seeded replications and run-level statistical estimates.
- `tests/test_simulator.cpp`: dependency-free unit and invariant tests.
- `tests/check_monte_carlo_csv.cmake`: validates aggregate Monte Carlo CSV output.
- `tests/check_monte_carlo_timeline.cmake`: validates capture/export of the first replication timeline.
- `app/server.py`: local-only HTTP service, scenario validation and subprocess adapter for the C++ engine.
- `app/static/`: dependency-free browser interface, charts, scenario comparison and downloads.
- `app/tests/test_server.py`: Python validation, HTTP integration and local-service security tests.
- `Dockerfile` and `docker-compose.yml`: repeatable local container deployment.
- `.github/workflows/ci.yml`: GCC/Clang build matrix, sanitizer, dashboard and container validation.

## Build and test

Release build:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DHECS_BUILD_TESTS=ON
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

GCC or Clang AddressSanitizer and UndefinedBehaviorSanitizer build:

```bash
cmake -S . -B build-sanitize -DCMAKE_BUILD_TYPE=Debug -DHECS_BUILD_TESTS=ON -DHECS_ENABLE_SANITIZERS=ON
cmake --build build-sanitize --parallel
ctest --test-dir build-sanitize --output-on-failure
```

Sanitizers are opt-in and intentionally fail configuration on unsupported compilers rather than silently producing an unsanitized build.

## Simulation invariants

The test suite protects these core behaviours:

- Every arrival remains in exactly one current state or is counted as a completed ED/inpatient discharge.
- ED occupancy, nursing use, physician use and inpatient census do not exceed configured capacities.
- Patients are selected by acuity and arrival order; a resource-infeasible critical queue does not block a feasible lower-acuity queue.
- Seeded simulations remain repeatable with the same C++ standard-library implementation.
- Diurnal arrival rates preserve configured expected volume over complete 24-hour cycles.
- Monte Carlo replications use the configured consecutive 32-bit seed sequence and preserve wraparound semantics.
- The optional first-replication output is the same run included in the Monte Carlo estimates; CSV export does not trigger a redundant simulation.

## Public API note

`run_monte_carlo(config, replications)` remains source-compatible. Callers that also need the first replication's timeline may pass a pointer to a caller-owned `SimulationResult` as the third argument. The pointer is optional and is populated only when the Monte Carlo run succeeds through its first replication.

## Model governance

HECS is an illustrative operational model, not a clinically validated system. Do not use it for patient-level triage, diagnosis, treatment or staffing mandates. Calibrate model assumptions only with appropriately approved aggregated operational data and obtain domain-expert review before any real operational use.


## Dashboard engineering

The browser client does not implement simulation rules. It submits validated scenario JSON to the local Python service; the service maps allowlisted fields to explicit command-line arguments and invokes the compiled C++ simulator with `shell=False`. The simulator emits schema-versioned JSON to a temporary directory. The API reads the result and returns it to the browser; temporary output is removed when the request completes.

The HTTP server serves only allowlisted static paths and API routes. It defaults to loopback, rejects non-loopback Host headers, checks browser Origin on POST requests, limits request bodies, rejects duplicate JSON keys, sets restrictive content-security headers and applies a subprocess timeout. The service is unauthenticated by design because it is intended for one local user; do not expose it to an untrusted network.

## App testing

With a built simulator executable:

```bash
HECS_BINARY=build/hecs_sim python -m unittest discover -s app/tests -v
node --check app/static/app.js
```

The integration tests exercise a zero-arrival single run, Monte Carlo JSON, parameter comparison, invalid requests, same-origin enforcement and static asset restrictions. The CMake JSON test validates both single-run and Monte Carlo output contracts.

## Container build

```bash
docker build -t hecs-dashboard:local .
docker compose up -d
docker compose logs -f
docker compose down
```
