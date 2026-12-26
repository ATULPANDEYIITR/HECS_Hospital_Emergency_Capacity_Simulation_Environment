# HECS: Hospital Emergency Capacity Simulation Environment

HECS is a C++17 command-line simulator for exploring how emergency department arrivals interact with treatment bays, clinical staffing and inpatient bed availability. It models acuity-prioritised queues, treatment, discharge, admission and ED boarding when ward beds are unavailable.

> **Scope:** HECS is an illustrative operational planning and educational model. It is not clinically validated and must not be used for patient-level triage, diagnosis, treatment or clinical decisions.

## Features

- Seeded Poisson arrival simulation with critical, urgent and standard acuity groups.
- Flat or hourly diurnal arrival patterns with a normalised 24-hour average demand and expected-volume regression coverage.
- Priority-based waiting queues and configurable ED bays, nurses, physicians and inpatient beds.
- Acuity-dependent treatment duration, admission probability and inpatient stay assumptions.
- ED boarding when ward beds are unavailable, with transfer when beds become available.
- Separate emergency department and inpatient discharge counts.
- Patient-flow accounting so arrivals reconcile to current states and completed exits.
- Wait-time, throughput, occupancy and resource-utilisation metrics.
- Repeatable Monte Carlo analysis across independent seeds, including means, sample standard deviations and approximate 95% Student-t intervals.
- Optional CSV time-series export for one run.
- Input validation, a dependency-free C++17 implementation and a CTest unit-test suite.

## Requirements

- C++17 compiler (GCC 10+, Clang 11+, or a current MSVC toolchain recommended).
- CMake 3.20 or newer.

No third-party C++ libraries or runtime services are required.

## Build

From the repository root:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DHECS_BUILD_TESTS=ON
cmake --build build --config Release --parallel
```

For an additional memory and undefined-behaviour check with GCC or Clang, use a separate build directory:

```bash
cmake -S . -B build-sanitize -DCMAKE_BUILD_TYPE=Debug -DHECS_BUILD_TESTS=ON -DHECS_ENABLE_SANITIZERS=ON
cmake --build build-sanitize --parallel
ctest --test-dir build-sanitize --output-on-failure
```

The executable is created at `build/hecs_sim` on Linux/macOS and typically at `build/Release/hecs_sim.exe` for a multi-configuration Windows generator.

## Run

Run the default 24-hour scenario:

```bash
./build/hecs_sim
```

Run a customised scenario:

```bash
./build/hecs_sim --hours 48 --arrival-rate 12 --ed-bays 16 --nurses 12 --physicians 6 --ward-beds 40 --seed 2026
```

Set a different patient mix and admission assumptions for a scenario:

```bash
./build/hecs_sim --hours 48 --arrival-rate 12 \\
  --critical-share 0.15 --urgent-share 0.35 --standard-share 0.50 \\
  --critical-admission-probability 0.80 \\
  --urgent-admission-probability 0.40 \\
  --standard-admission-probability 0.10 --seed 2026
```

Run 100 independent simulations and estimate the distribution of key operational metrics:

```bash
./build/hecs_sim --hours 48 --arrival-rate 12 --arrival-profile diurnal \\
  --replications 100 --seed 2026 --summary-csv monte-carlo-summary.csv
```

Export time-series data for a single run:

```bash
./build/hecs_sim --hours 24 --arrival-rate 10 --seed 42 --csv results.csv
```

When `--replications` is greater than one, `--csv` contains only the first replication's timeline. HECS captures that timeline during the Monte Carlo loop, so requesting both CSV outputs does not execute an extra simulation. Use `--summary-csv` to export aggregate Monte Carlo estimates as rows with replication count, first/last seed, mean, sample standard deviation and lower/upper 95% interval. The summary CSV requires at least two replications. The time-series CSV is not a pooled or average timeline.

See every supported option:

```bash
./build/hecs_sim --help
```

### Command-line options

| Option | Range | Default | Description |
|---|---:|---:|---|
| `--hours` | 1-720 | 24 | Simulation horizon in hours |
| `--step-minutes` | 1-60 | 5 | Time-step duration in minutes |
| `--arrival-rate` | 0-10000 | 8 | Average expected patient arrivals per hour |
| `--arrival-profile` | flat / diurnal | flat | Constant or illustrative hourly arrival pattern |
| `--ed-bays` | 1-10000 | 12 | Emergency treatment bays |
| `--nurses` | 1-10000 | 8 | Available nurses |
| `--physicians` | 1-10000 | 4 | Available physicians |
| `--ward-beds` | 0-100000 | 30 | Inpatient beds available to admitted patients |
| `--critical-share` | 0-1 | 0.10 | Share of arrivals assigned critical acuity |
| `--urgent-share` | 0-1 | 0.30 | Share of arrivals assigned urgent acuity |
| `--standard-share` | 0-1 | 0.60 | Share of arrivals assigned standard acuity |
| `--critical-admission-probability` | 0-1 | 0.75 | Admission probability after critical treatment |
| `--urgent-admission-probability` | 0-1 | 0.35 | Admission probability after urgent treatment |
| `--standard-admission-probability` | 0-1 | 0.10 | Admission probability after standard treatment |
| `--seed` | 0-4294967295 | 42 | First random seed in a run or replication sequence |
| `--replications` | 1-1000 | 1 | Number of independent runs; 2-1000 enables Monte Carlo statistics |
| `--csv PATH` | non-empty path | none | Write one run's time series to a CSV file |
| `--summary-csv PATH` | non-empty path | none | Write Monte Carlo metric estimates; requires 2+ replications |
| `--help` | n/a | n/a | Print usage |

The three acuity shares must each be between 0 and 1 and must sum to 1.0. Each admission probability must be between 0 and 1. All six values are model assumptions, not clinical estimates. The run summary prints the effective values used for the scenario.

For Monte Carlo runs, replication `i` uses seed `base_seed + i`, beginning at zero. Unsigned 32-bit seed wraparound is defined. The program reports the mean, sample standard deviation and approximate two-sided 95% Student-t interval for the mean of each displayed metric. These intervals describe Monte Carlo sampling uncertainty under the selected model assumptions; they do not capture uncertainty in the assumptions themselves. Small replication counts can produce unstable intervals, and skewed or zero-heavy metrics may not satisfy the usual t-interval assumptions. Use the output as a simulation diagnostic, not as a clinical or staffing guarantee.

The `--csv` output includes simulation minute, effective expected arrivals per hour, waiting patients, patients in treatment, boarding patients, inpatients, ED bays occupied, nurses in use and physicians in use. The diurnal pattern redistributes arrivals across the day but is normalised to preserve the configured average daily arrival count. Generated CSV files are ignored by Git by default.

## Test

```bash
cmake -S . -B build -DHECS_BUILD_TESTS=ON
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

The tests cover configuration validation, zero arrivals, seeded repeatability, boarding with no ward beds, resource utilisation bounds, capacity overflow, patient-flow conservation, flat and diurnal arrival profiles, daily normalisation, Monte Carlo seed sequencing and reproducible uncertainty estimates. CLI help, end-to-end single-run and Monte Carlo smoke tests, summary-CSV content validation, and invalid-input handling are also registered with CTest.

## Configuration

All supported scenario settings are command-line arguments. HECS does not read environment variables and does not require a `.env` file. `.env.example` is retained as a clear configuration note for deployment tooling.

The acuity mix, admission probabilities and arrival profile can be set from the command line. The built-in diurnal curve is a synthetic illustrative pattern, not an empirical hospital arrival curve. Treatment-duration ranges and inpatient-stay assumptions are fixed in the simulator implementation. These values are not validated hospital benchmarks.

## Architecture

```text
include/hecs/simulator.hpp   Public configuration, results and estimates
src/simulator.cpp           Discrete-time simulation engine and acuity FIFO scheduler
src/monte_carlo.cpp         Independent replications and interval estimates
main.cpp                    Command-line parsing, reporting and CSV export
tests/test_simulator.cpp    Dependency-free unit tests
tests/check_monte_carlo_csv.cmake  Monte Carlo summary CSV content check
tests/check_monte_carlo_timeline.cmake  First-replication time-series CSV check
docs/development.md          Developer workflow, architecture and sanitizer guidance
docs/model.md               Model flow, outputs and limitations
.github/workflows/ci.yml    Automated build, tests and CLI smoke test
```

## Deployment and distribution

HECS is a local command-line program. Build it on the target operating system using the commands above, then distribute the resulting executable together with this README and the model documentation. CMake install rules are available:

```bash
cmake --install build --prefix ./install
```

The GitHub Actions workflow builds and tests pushes and pull requests targeting `main` with both GCC and Clang on Ubuntu. No cloud deployment, external API, secret or paid service is required or configured.

## Troubleshooting

- **CMake is too old:** install CMake 3.20 or newer and rerun the configure command.
- **Compiler cannot find C++17 support:** use a current GCC, Clang or MSVC toolchain.
- **Input error:** check option spelling and values against the supported ranges in `--help`.
- **CSV cannot be written:** verify that the destination directory exists and that the current user has write permission.
- **Large waiting or boarding counts:** change the scenario's ED, staff or ward capacity assumptions, or lower the arrival rate. This changes the scenario; it does not establish a real-world staffing recommendation.
- **Different results on another platform:** use the same compiler standard-library implementation, scenario settings and seed when comparing runs.

## License

No license is currently specified for this repository. Do not assume that the source code is licensed for redistribution or commercial use until the repository owner adds a license.
