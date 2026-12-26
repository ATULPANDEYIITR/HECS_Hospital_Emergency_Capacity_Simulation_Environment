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
- Python 3.10 or newer for the browser dashboard.
- Docker Engine and Docker Compose v2 for the authenticated multi-user deployment.

The C++ simulation engine has no third-party library dependency. The local-only dashboard uses the Python standard library and static assets. The authenticated deployment uses the pinned Psycopg 3 driver and PostgreSQL 16. No npm or frontend package manager is required.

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

Write versioned JSON output for integration with other tools:

```bash
./build/hecs_sim --hours 24 --arrival-rate 8 --seed 42 --json result.json
```

The JSON schema contains scenario configuration, single-run metrics or Monte Carlo estimates, the first-run time series and explicit model limitations.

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
| `--json PATH` | non-empty path | none | Write structured JSON scenario, metrics and timeline output |
| `--help` | n/a | n/a | Print usage |

Acuity shares are proportions on a 0–1 scale (for example, 0.10 means 10%). The three shares must sum to 1.0. Each admission probability must be between 0 and 1. All six values are model assumptions, not clinical estimates. The run summary prints the effective values used for the scenario.

For Monte Carlo runs, replication `i` uses seed `base_seed + i`, beginning at zero. Unsigned 32-bit seed wraparound is defined. The program reports the mean, sample standard deviation and approximate two-sided 95% Student-t interval for the mean of each displayed metric. These intervals describe Monte Carlo sampling uncertainty under the selected model assumptions; they do not capture uncertainty in the assumptions themselves. Small replication counts can produce unstable intervals, and skewed or zero-heavy metrics may not satisfy the usual t-interval assumptions. Use the output as a simulation diagnostic, not as a clinical or staffing guarantee.

The `--csv` output includes simulation minute, effective expected arrivals per hour, waiting patients, patients in treatment, boarding patients, inpatients, ED bays occupied, nurses in use and physicians in use. The diurnal pattern redistributes arrivals across the day but is normalised to preserve the configured average daily arrival count. Generated CSV files are ignored by Git by default.

## Test

```bash
cmake -S . -B build -DHECS_BUILD_TESTS=ON
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

The tests cover configuration validation, zero arrivals, seeded repeatability, boarding with no ward beds, resource utilisation bounds, capacity overflow, patient-flow conservation, flat and diurnal arrival profiles, daily normalisation, Monte Carlo seed sequencing and reproducible uncertainty estimates. CLI help, end-to-end single-run and Monte Carlo smoke tests, summary-CSV content validation, and invalid-input handling are also registered with CTest.

## Browser dashboard

The optional dashboard provides a responsive local interface for scenario setup, simulation runs, Monte Carlo estimates, patient-flow charts, one-parameter sensitivity comparisons and JSON/CSV downloads. It invokes the same C++ executable as the command line; simulation calculations are not duplicated in browser JavaScript.

After building the C++ executable, start the dashboard from the repository root:

```bash
python app/server.py --binary ./build/hecs_sim
```

On Windows with a multi-configuration CMake generator:

```powershell
python app/server.py --binary .\\build\\Release\\hecs_sim.exe
```

The Windows helper script configures, builds and starts the dashboard:

```powershell
.\\scripts\\start_dashboard.ps1
```

Open http://127.0.0.1:8080. Stop the server with Ctrl+C. Use `--port 8090` to select another local port. The API exposes `GET /api/health`, `POST /api/run` and `POST /api/compare`; request bodies are validated JSON, limited to 32 KiB, and simulation processes have a configurable time limit (`--timeout`, default 120 seconds).

The direct Python launcher is a local-only, single-user mode without authentication or persistence. Use it only on the same trusted machine. The Docker Compose deployment is a separate authenticated multi-user mode with named accounts, role-based access control and PostgreSQL-backed operational investigation cases. Do not submit patient-identifiable information, patient records or confidential clinical data in either mode.

See **[Authenticated multi-user deployment](#authenticated-multi-user-deployment)** for account setup, roles, case management and deployment security.

## Configuration

All supported scenario settings are command-line arguments. HECS does not read environment variables and does not require a `.env` file. `.env.example` is retained as a clear configuration note for deployment tooling.

The acuity mix, admission probabilities and arrival profile can be set from the command line. The built-in diurnal curve is a synthetic illustrative pattern, not an empirical hospital arrival curve. Treatment-duration ranges and inpatient-stay assumptions are fixed in the simulator implementation. These values are not validated hospital benchmarks.

## Architecture

```text
include/hecs/simulator.hpp   Public configuration, results and estimates
src/simulator.cpp           Discrete-time simulation engine and acuity FIFO scheduler
src/monte_carlo.cpp         Independent replications and interval estimates
main.cpp                    Command-line parsing, reporting, CSV and JSON export
app/server.py               Local-only Python HTTP service and C++ process adapter
app/multiuser.py             Authenticated API, sessions, CSRF and case authorization
app/multiuser_server.py      Authenticated service entry point
app/db.py                    PostgreSQL data access and migration runner
app/security.py              Password hashing and role/ownership policy
app/migrations/              PostgreSQL schema migrations
app/static/secure.js         Named-user login and case-management interface
app/static/secure.css        Authenticated dashboard styling
app/tests/test_server.py     Local dashboard API, validation and security tests
app/tests/test_multiuser.py  PostgreSQL-backed authentication and RBAC tests
Dockerfile                   Multi-stage non-root authenticated application image
docker-compose.yml           Loopback app plus persistent PostgreSQL deployment
scripts/smoke_multiuser.py    Container login, CSRF and case-persistence smoke test
scripts/start_dashboard.ps1 Windows build and dashboard launcher
tests/test_simulator.cpp    Dependency-free unit tests
tests/check_monte_carlo_csv.cmake  Monte Carlo summary CSV content check
tests/check_monte_carlo_timeline.cmake  First-replication time-series CSV check
docs/development.md          Developer workflow, architecture and sanitizer guidance
docs/model.md               Model flow, outputs and limitations
.github/workflows/ci.yml    Automated build, tests and CLI smoke test
```

## Deployment and distribution

### Local browser app

Start the dashboard with the Python command above or the Windows helper script. The dashboard has no external runtime service and runs the C++ simulator as a child process. CMake installation remains available for CLI distribution:

```bash
cmake --install build --prefix ./install
```

### Docker deployment: authenticated multi-user mode

The Compose deployment runs PostgreSQL 16 and the authenticated HECS application. It is distinct from the direct local-only Python launcher.

1. Create a private environment file and replace every example password with a unique random secret:

```powershell
Copy-Item .env.example .env
notepad .env
```

Generate a random secret when needed:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set three different generated values for `POSTGRES_PASSWORD`, `HECS_DB_PASSWORD` and `HECS_BOOTSTRAP_ADMIN_PASSWORD`. `POSTGRES_USER` is the database bootstrap administrator; the Compose init script creates the separate, non-superuser `HECS_DB_USER` role used by the application. Do not reuse the PostgreSQL administrator password for the application account. The restricted application database role is granted only database-connect and schema create/use privileges; the application does not connect as the PostgreSQL superuser. The bootstrap HECS admin is created only when no active administrator exists; its password is stored as a salted PBKDF2 hash. The bootstrap password is not returned by the application.

2. Start the application:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f hecs-dashboard
```

3. Open http://127.0.0.1:8080 and sign in with the bootstrap username and password from `.env`. Create individual accounts from **Named users and roles**. New accounts must change their temporary password on first sign-in.

Stop the application without deleting database data:

```powershell
docker compose down
```

To deliberately delete the database volume as well, use `docker compose down --volumes`. This permanently deletes the stored users, cases, case events and attached simulation runs.

The image uses a multi-stage C++ build, a Python slim runtime, a non-root service user, a read-only application filesystem, isolated temporary storage, dropped Linux capabilities and a health check. PostgreSQL data persists in the named Docker volume. The host port is bound to loopback only by default.

### Continuous integration

GitHub Actions checks GCC and Clang builds, CTest, sanitizer runs, the browser API integration suite, JavaScript syntax and Docker build/HTTP startup. No third-party API key or paid service is required.
 
## Authenticated multi-user deployment

The authenticated Compose deployment adds named accounts and server-side role enforcement. It stores operational investigation metadata in PostgreSQL and records case changes and linked simulation results. It does not provide a patient record system and the case schema deliberately has no patient name, medical record number or clinical-note fields.

### Roles and permissions

| Role | Permissions |
|---|---|
| Administrator | Create users, assign roles, activate/deactivate accounts, read/update all cases, assign cases, review cases, run simulations |
| Investigator | Create cases, read/update cases they created or are assigned, run and attach simulations |
| Reviewer | Read all cases, add review notes, move cases to review or closed status |
| Viewer | Read all cases; no create, update or simulation permissions |

Authorization is enforced by the API, not just by hiding browser controls. Investigator case access is scoped to the creator or assigned investigator. Case events are recorded in an append-only application workflow. Simulation inputs and JSON results are stored against the case that initiated them.

### Authentication and security controls

- Individual named usernames; no shared default user and no public self-registration.
- PBKDF2-HMAC-SHA256 password hashes with per-account random salts. Plain-text passwords are not stored.
- Temporary passwords require change at first sign-in.
- Server-side random session tokens are stored as SHA-256 hashes; sessions expire after eight hours.
- HttpOnly, SameSite=Strict session cookies, a separate CSRF token, same-origin checks and a configurable Secure cookie flag.
- Failed-login lockout after repeated incorrect attempts.
- Role changes, account deactivation and password resets revoke the affected user's sessions.
- Last active administrator cannot be demoted or deactivated.
- Case fields, request sizes, query filters and simulation inputs are validated on the server.
- PostgreSQL migration versioning and persistent database storage.

### HTTP API

| Method | Path | Access |
|---|---|---|
| POST | `/api/auth/login` | Public login |
| GET | `/api/auth/session` | Session status |
| POST | `/api/auth/logout` | Authenticated + CSRF |
| POST | `/api/auth/change-password` | Authenticated + CSRF |
| GET / POST | `/api/cases` | Role-based case register |
| GET / PATCH | `/api/cases/{id}` | Role and case-scope checked |
| POST | `/api/cases/{id}/simulations` | Investigator/admin on accessible case |
| GET / POST | `/api/admin/users` | Administrator |
| PATCH | `/api/admin/users/{id}` | Administrator |
| POST | `/api/run`, `/api/compare` | Roles with simulation permission |
| GET | `/api/health` | Service and database status |

All state-changing authenticated requests require same-origin Origin and the CSRF token. The API returns 404 for a case outside an investigator's scope so that inaccessible case identifiers are not disclosed.

### Operational deployment boundary

The checked-in Compose file binds to `127.0.0.1` only. For a shared deployment, place the service behind a correctly configured HTTPS reverse proxy, set `HECS_COOKIE_SECURE=true`, set `HECS_ALLOWED_HOSTS` to the exact public hostname, use a managed secret store, restrict PostgreSQL network access and establish automated encrypted database backups and restore tests. Do not expose the application or PostgreSQL directly to the public internet. The bundled HTTP server is not a production TLS terminator.

Before handling confidential operational material, arrange independent security review, threat modelling, backup/restore validation, retention and access policies, and applicable organisational approvals. MFA/SSO, email verification, central audit export and formal incident response are not implemented in this release. Do not store patient-identifiable information, patient records or details that would enable patient identification. HECS remains an illustrative, non-clinically-validated planning model; case management does not turn simulation output into a clinical recommendation.

## Troubleshooting

- **CMake is too old:** install CMake 3.20 or newer and rerun the configure command.
- **Compiler cannot find C++17 support:** use a current GCC, Clang or MSVC toolchain.
- **Input error:** check option spelling and values against the supported ranges in `--help`.
- **CSV cannot be written:** verify that the destination directory exists and that the current user has write permission.
- **Large waiting or boarding counts:** change the scenario's ED, staff or ward capacity assumptions, or lower the arrival rate. This changes the scenario; it does not establish a real-world staffing recommendation.
- **Different results on another platform:** use the same compiler standard-library implementation, scenario settings and seed when comparing runs.

## License

No license is currently specified for this repository. Do not assume that the source code is licensed for redistribution or commercial use until the repository owner adds a license.
