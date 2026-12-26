# Developer guide

## Project structure

- `main.cpp`: command-line parsing, human-readable reporting and CSV writers.
- `include/hecs/simulator.hpp`: public configuration and result types plus simulation APIs.
- `src/simulator.cpp`: discrete-time event processing, patient flow, resource accounting and acuity queues.
- `src/monte_carlo.cpp`: independent seeded replications and run-level statistical estimates.
- `tests/test_simulator.cpp`: dependency-free unit and invariant tests.
- `tests/check_monte_carlo_csv.cmake`: validates aggregate Monte Carlo CSV output.
- `tests/check_monte_carlo_timeline.cmake`: validates capture/export of the first replication timeline.
- `.github/workflows/ci.yml`: GCC/Clang build matrix and sanitizer validation.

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
