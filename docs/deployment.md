# HECS deployment guide

## Deployment choices

HECS can run as a C++ command-line simulator, a local-only single-user browser dashboard, or an authenticated multi-user browser application backed by PostgreSQL. The two browser modes use the same C++ simulation executable but have separate server entry points. The authenticated mode persists operational investigation cases, case-event history and simulations linked to cases. Neither mode is a patient record system.

## Local deployment

### Requirements

- CMake 3.20 or newer.
- A C++17 compiler.
- Python 3.10 or newer.
- The local-only dashboard uses the Python standard library.
- The authenticated deployment requires Docker Compose v2 and the pinned Psycopg dependency from `requirements.txt`.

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

## Authenticated multi-user Docker deployment

Copy the environment template and replace its database and administrator passwords with unique random values:

```powershell
Copy-Item .env.example .env
notepad .env
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set three different random values for `POSTGRES_PASSWORD`, `HECS_DB_PASSWORD` and `HECS_BOOTSTRAP_ADMIN_PASSWORD`. `POSTGRES_USER` is the PostgreSQL bootstrap administrator. A one-time initialization script creates the separate `HECS_DB_USER` role with schema-level privileges; the application never uses the database superuser account. Do not commit `.env` to Git. The first startup creates the configured named administrator only when no active administrator exists.

Build and start PostgreSQL and the authenticated application:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f hecs-dashboard
```

Open http://127.0.0.1:8080. Sign in with the bootstrap credentials and create individual named accounts. Newly created accounts must change their temporary password before entering the workspace.

Stop without deleting data with `docker compose down`. Do not use `docker compose down --volumes` unless permanently deleting the database is intended. The PostgreSQL named volume persists users, cases, case events and stored simulation runs. The application role is separate from the PostgreSQL bootstrap superuser. The initialization script runs only when PostgreSQL creates a fresh data directory; preserve the app-role credentials in `.env` when restarting an existing database volume.

## HTTP endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Dashboard |
| GET | `/static/styles.css` | Dashboard styling |
| GET | `/static/app.js` | Dashboard client |
| GET | `/api/health` | Application and database health |
| POST | `/api/auth/login` | Named-user login |
| GET | `/api/auth/session` | Current account/session |
| POST | `/api/auth/logout` | Revoke current session |
| POST | `/api/auth/change-password` | Change temporary/current password |
| GET / POST | `/api/cases` | List or create investigation cases |
| GET / PATCH | `/api/cases/{id}` | Read/update a permission-scoped case |
| POST | `/api/cases/{id}/simulations` | Run and persist a case-linked simulation |
| GET / POST | `/api/admin/users` | List/create users (admin) |
| PATCH | `/api/admin/users/{id}` | Update user role/status (admin) |
| POST | `/api/run` | Execute one scenario or Monte Carlo set |
| POST | `/api/compare` | Compare baseline with one adjusted parameter |

The API accepts JSON only. Requests are limited to 32 KiB. Scenario fields and parameter bounds are validated by the server and again by the C++ engine. Subprocess execution uses an argument array, not a shell string. The default execution time limit is 120 seconds and may be changed with the server's `--timeout` option (maximum 600 seconds).

## Security boundary

The original direct launcher (`python app/server.py`) remains a local-only, unauthenticated single-user mode and must bind to loopback. The Docker Compose service is a separate authenticated multi-user mode. It enforces named accounts and roles on the server, scopes investigator access to cases created by or assigned to that investigator, and persists case history and simulation outputs in PostgreSQL.

Authentication controls include salted PBKDF2 password hashing, eight-hour server-side sessions, HttpOnly/SameSite cookies, CSRF token validation, same-origin checks, failed-login lockout, first-login password changes, session invalidation after role/account/password changes, and protection against disabling the last active administrator. The database schema stores operational incident information only; do not enter patient identifiers, clinical notes or patient records.

The Compose file publishes the application on host loopback only. For shared use, terminate TLS at a hardened reverse proxy, set `HECS_COOKIE_SECURE=true`, set `HECS_ALLOWED_HOSTS` to the exact external hostname, protect secrets outside source control, limit database network access, and configure encrypted backups with restore tests. The built-in HTTP server is not a TLS terminator and the application must not be exposed directly to the public internet. MFA/SSO, central audit export and formal incident response are not included in this version. Independent security and organisational review is required before storing confidential operational information.

HECS is not clinically validated. Simulation outputs are illustrative model results and must not be used for patient-level triage, diagnosis, treatment or staffing mandates.

## Operations and troubleshooting

- Check `GET /api/health` to verify that the local dashboard has started.
- If startup reports that the simulator cannot be found, supply the absolute executable path with `--binary` or set `HECS_SIMULATOR`.
- If a run reaches the time limit, reduce the horizon or replication count. The time limit is a process safeguard, not a simulation accuracy setting.
- If Docker is unavailable, use the local Python launch method.
- The authenticated Docker mode stores users, cases, event history and attached simulation runs in PostgreSQL. Protect and back up the Docker volume; test restore procedures. The direct local-only launcher does not persist cases.
