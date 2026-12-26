# HECS deployment guide

## Deployment choices

HECS can run as a C++ command-line simulator or as an optional browser dashboard over the same simulator executable. The dashboard is a single-user, local-only application. It does not store scenario data or patient records.

## Local deployment

### Requirements

- CMake 3.20 or newer.
- A C++17 compiler.
- Python 3.10 or newer.
- No Python packages are installed; the dashboard uses the standard library.

### Linux and macOS

Build the engine and launch the dashboard:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DHECS_BUILD_TESTS=ON
cmake --build build --parallel
ctest --test-dir build --output-on-failure
python app/server.py --binary ./build/hecs_sim --host 127.0.0.1 --port 8080
```

Open http://127.0.0.1:8080.

### Windows PowerShell

From the repository root:

```powershell
.\\scripts\\start_dashboard.ps1
```

To select another port:

```powershell
.\\scripts\\start_dashboard.ps1 -Port 8090
```

### Direct CLI integration

```bash
./build/hecs_sim --hours 24 --arrival-rate 8 --seed 42 --json result.json
./build/hecs_sim --hours 48 --arrival-rate 12 --replications 100 --seed 2026 --json monte-carlo.json
```

The Monte Carlo JSON contains estimates and the first replication's time series. The JSON output is versioned with `schema_version: 1`.

## Docker deployment

Build and start with Docker Compose:

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f
```

Open http://127.0.0.1:8080. Stop the service:

```bash
docker compose down
```

The multi-stage image compiles the C++ simulator in a builder stage and copies only the executable into a Python slim runtime. The service runs as an unprivileged user, the root filesystem is read-only, /tmp is an isolated temporary filesystem, Linux capabilities are dropped, no-new-privileges is enabled, and the container has a health check. Compose binds the published port to the host loopback address only.

## HTTP endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Dashboard |
| GET | `/static/styles.css` | Dashboard styling |
| GET | `/static/app.js` | Dashboard client |
| GET | `/api/health` | Local service health |
| POST | `/api/run` | Execute one scenario or Monte Carlo set |
| POST | `/api/compare` | Compare baseline with one adjusted parameter |

The API accepts JSON only. Requests are limited to 32 KiB. Scenario fields and parameter bounds are validated by the server and again by the C++ engine. Subprocess execution uses an argument array, not a shell string. The default execution time limit is 120 seconds and may be changed with the server's `--timeout` option (maximum 600 seconds).

## Security boundary

The dashboard is intentionally unauthenticated and designed for use by one person on the same machine. The Python server binds to `127.0.0.1` by default and accepts loopback Host values only. The supplied Compose file publishes the port on `127.0.0.1` only. Do not publish the dashboard to a LAN, cloud VM, reverse proxy or public internet.

The service does not accept file uploads, does not expose arbitrary filesystem paths, does not enable CORS, and does not persist simulation results. Each run uses a temporary directory that is removed when the request finishes. The browser downloads reports at the user's request.

Do not submit patient-identifiable information or confidential hospital records. HECS is not clinically validated and must not be used for patient-level triage, diagnosis or treatment decisions. A true multi-user or public deployment would require a separately designed authentication, authorization, TLS, privacy, audit and operational-security architecture plus clinical/model governance.

## Operations and troubleshooting

- Check `GET /api/health` to verify that the local dashboard has started.
- If startup reports that the simulator cannot be found, supply the absolute executable path with `--binary` or set `HECS_SIMULATOR`.
- If a run reaches the time limit, reduce the horizon or replication count. The time limit is a process safeguard, not a simulation accuracy setting.
- If Docker is unavailable, use the local Python launch method.
- No persistent database exists. Save exported JSON/CSV reports to the location you manage and protect.
