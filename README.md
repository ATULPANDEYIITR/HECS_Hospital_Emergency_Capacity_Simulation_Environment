# HECS: Hospital Emergency Capacity Simulation Environment

HECS is a C++17 command-line simulator for exploring how emergency department arrivals interact with treatment bays, clinical staffing and inpatient bed availability. It models acuity-prioritised queues, treatment, discharge, admission and ED boarding when ward beds are unavailable.

> **Scope:** HECS is an illustrative operational planning and educational model. It is not clinically validated and must not be used for patient-level triage, diagnosis, treatment or clinical decisions.

## Features

- Seeded Poisson arrival simulation with critical, urgent and standard acuity groups.
- Priority-based waiting queues and configurable ED bays, nurses, physicians and inpatient beds.
- Acuity-dependent treatment duration, admission probability and inpatient stay assumptions.
- ED boarding when ward beds are unavailable, with transfer when beds become available.
- Wait-time, throughput, occupancy and resource-utilisation metrics.
- Optional CSV time-series export for further analysis.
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

Export time-series data:

```bash
./build/hecs_sim --hours 24 --arrival-rate 10 --seed 42 --csv results.csv
```

See every supported option:

```bash
./build/hecs_sim --help
```

### Command-line options

| Option | Range | Default | Description |
|---|---:|---:|---|
| `--hours` | 1-720 | 24 | Simulation horizon in hours |
| `--step-minutes` | 1-60 | 5 | Time-step duration in minutes |
| `--arrival-rate` | 0-10000 | 8 | Expected patient arrivals per hour |
| `--ed-bays` | 1-10000 | 12 | Emergency treatment bays |
| `--nurses` | 1-10000 | 8 | Available nurses |
| `--physicians` | 1-10000 | 4 | Available physicians |
| `--ward-beds` | 0-100000 | 30 | Inpatient beds available to admitted patients |
| `--seed` | 0-4294967295 | 42 | Random seed for repeatable runs |
| `--csv PATH` | non-empty path | none | Write the time series to a CSV file |
| `--help` | n/a | n/a | Print usage |

The `--csv` output includes simulation minute, waiting patients, patients in treatment, boarding patients, inpatients, ED bays occupied, nurses in use and physicians in use. Generated CSV files are ignored by Git by default.

## Test

```bash
cmake -S . -B build -DHECS_BUILD_TESTS=ON
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

The tests cover default and invalid configuration, zero arrivals, seeded repeatability, boarding with no ward beds, and resource utilisation bounds. CLI help, an end-to-end simulation smoke run and invalid-input handling are also registered with CTest.

## Configuration

All supported scenario settings are command-line arguments. HECS does not read environment variables and does not require a `.env` file. `.env.example` is retained as a clear configuration note for deployment tooling.

The acuity mix, admission probabilities, treatment-duration ranges and inpatient-stay range are documented in [docs/model.md](docs/model.md) and defined in the simulator configuration/source. They are assumptions, not validated hospital benchmarks.

## Architecture

```text
include/hecs/simulator.hpp   Public simulation configuration and result types
src/simulator.cpp           Discrete-time simulation engine
main.cpp                    Command-line parsing, reporting and CSV export
tests/test_simulator.cpp     Dependency-free unit tests
docs/model.md               Model flow, outputs and limitations
.github/workflows/ci.yml    Automated build, tests and CLI smoke test
```

## Deployment and distribution

HECS is a local command-line program. Build it on the target operating system using the commands above, then distribute the resulting executable together with this README and the model documentation. CMake install rules are available:

```bash
cmake --install build --prefix ./install
```

The GitHub Actions workflow builds and tests pushes and pull requests targeting `main`. No cloud deployment, external API, secret or paid service is required or configured.

## Troubleshooting

- **CMake is too old:** install CMake 3.20 or newer and rerun the configure command.
- **Compiler cannot find C++17 support:** use a current GCC, Clang or MSVC toolchain.
- **Input error:** check option spelling and values against the supported ranges in `--help`.
- **CSV cannot be written:** verify that the destination directory exists and that the current user has write permission.
- **Large waiting or boarding counts:** increase the relevant ED/staff/ward capacity or lower the arrival rate for an exploratory scenario. This changes the scenario; it does not establish a real-world staffing recommendation.
- **Different results on another platform:** use the same compiler standard-library implementation, scenario settings and seed when comparing runs.

## License

No license is currently specified for this repository. Do not assume that the source code is licensed for redistribution or commercial use until the repository owner adds a license.
