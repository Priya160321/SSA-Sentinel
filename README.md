# SSA Sentinel

SSA Sentinel ingests and investigates OMM-field JSON and legacy TLE records, predicts station passes and downlink Doppler, and retains the earlier TLE quality dashboard. The ESP32 DDS/counter simulator is a later phase; optional SDR observations remain separate from laboratory evidence.

The dashboard's existing risk scores are legacy heuristics. They are not attack probabilities, hardware measurements, or the planned orbital-to-frequency comparison results.

## Project layout

```text
ssa/
├── app/                  # FastAPI application and services
├── alembic/              # Existing database revisions; history retained
├── tests/                # Backend tests
├── web/                  # React, TypeScript, Vite, Tailwind frontend
│   └── src/styles/        # Shared application color tokens
├── docker/               # Custom supporting-service assets only when needed
├── data/                 # Local generated evidence/runtime files (ignored)
├── plans/                # Current requirements and migration tracking
├── Dockerfile            # Backend image
├── docker-compose.yml
├── pyproject.toml
└── uv.lock
```

There is one Python project at the root and one frontend project in `web/`. Backend and web environment templates are kept beside their respective projects. Do not put secrets in Vite variables; Vite values are public and baked into its build.

## Requirements and local setup

- Python 3.12 (uv downloads a compatible Python when needed).
- Node.js 22.12 or newer and npm for the frontend.
- Docker Compose runs PostgreSQL 16 for both local development and the containerized app. Both modes use the same `db_data` database volume.
- Tests use isolated in-memory SQLite.

Install uv and Node.js 22.12+ first. uv reads `.python-version` and downloads the required Python 3.12 automatically. Node's version line is recorded in `web/.node-version`.

### Run locally with PostgreSQL in Docker

Create the root environment file once. Keep any existing `.env` so local credentials are not overwritten:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
uv sync
```

On macOS or Linux, run the same setup from the repository root:

```sh
test -f .env || cp .env.example .env
uv sync
```

Set `JWT_SECRET` in the root `.env` to a unique random value of at least 32 characters. For local backend runs, `DATABASE_URL` must point to the Compose PostgreSQL service through `localhost:5432`; the value in `.env.example` already does this. Generate a signing secret with `uv run python -c "import secrets; print(secrets.token_urlsafe(48))"`. The example `.env` uses `admin`/`admin`; change `SEED_ADMIN_USERNAME` and `SEED_ADMIN_PASSWORD` if you want a different development account. This password is for local development only.

Start PostgreSQL 16 from the repository root. This is the same database used by the Docker app:

```sh
docker compose up -d db
```

Then, from the repository root, apply the schema, create any missing development accounts, and start the local API. These commands work in PowerShell, macOS, and Linux shells:

```powershell
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app --reload --port 8000
```

The seed command reads `SEED_ADMIN_*` and inserts the admin account into PostgreSQL. It stores an Argon2 password hash, role, and account metadata; the login form checks this record. Seeding does not create tables (Alembic does that). It is safe to rerun: an existing username is skipped, so changing the password in `.env` does not change an existing account's password. Open `http://localhost:8000/docs` for the API reference.

## Frontend

Open a second terminal. In PowerShell:

```powershell
Set-Location web
npm ci
npm run lint
npm run build
npm run dev
```

On macOS or Linux, use `cd web` in place of `Set-Location web`; the npm commands are the same. The Vite server runs at `http://localhost:5173` and proxies `/api` requests to the local backend at `http://127.0.0.1:8000`. Keep the PostgreSQL container and local backend running in separate terminals.

The Vite server proxies `/api` to `http://127.0.0.1:8000`; nginx forwards the same `/api` paths to the Compose backend. Existing API paths remain unchanged. `VITE_API_BASE_URL` is optional and public; use `/` for same-origin deployment or set a deliberate public API origin in `web/.env.local`/the frontend build environment. It cannot contain secrets.

Application palette values live in `web/src/styles/theme.css`. Tailwind's application palette aliases and the Chart.js/Cesium consumers use those CSS tokens, so edit the theme file to change shared colors.

## Docker Compose

Create the root `.env` if needed, set a unique `JWT_SECRET` of at least 32 characters, and run these commands from the repository root. They are the same on Windows, macOS, and Linux:

```sh
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

The combined stack starts PostgreSQL, applies Alembic migrations, creates the development admin from the root `.env` when its seed password is set, then starts the API and nginx frontend. Open `http://localhost:8080` for the web app and `http://localhost:8000/docs` for the API. Both local and Docker app runs use the same PostgreSQL 16 container and persistent `db_data` volume. The seed step stores a password hash and role in the `users` table; it skips an existing username and does not reset its password when `.env` changes. The migration from the previous release removes Operator accounts and preserves their audit entries with the user link cleared.

To run the backend and its required database, without the frontend:

```sh
docker compose up --build -d backend
```

To run the frontend together with its backend and database:

```sh
docker compose up --build -d frontend
```

Compose starts the frontend's required services automatically. For a static UI preview without the API, run the frontend container without dependencies:

```sh
docker compose run --build --no-deps --service-ports frontend
```

It serves the UI at `http://localhost:8080`; API calls need the backend container running. To run frontend and backend as separate commands while keeping the API connected, start the backend first with `docker compose up --build -d backend`, then in another terminal run `docker compose up --build -d frontend`.

Stop containers without deleting the database volume with `docker compose stop`. Avoid `docker compose down -v` when you need to keep local database data. The Compose-only signing-key fallback is for isolated local development; set a unique secret for any shared or deployed environment.

The database uses the stock `postgres:16-alpine` image. Add custom supporting-service files under `docker/` only when a real service requirement needs them. Serial hardware is accessed by the separate host worker, not through container USB passthrough.

## Configuration

Backend settings are loaded once through `app/core/settings.py`, from environment variables first and the root `.env` second. Optional provider credentials can stay empty; their providers report unconfigured. The recognized values are:

| Setting | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL 16 URL for local and Docker app runs; SQLite is used by tests. |
| `JWT_SECRET` | Required stable signing secret, at least 32 characters. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Positive token lifetime; defaults to 60. |
| `CORS_ALLOWED_ORIGINS` | Comma-separated frontend origins. |
| `SPACETRACK_USERNAME`, `SPACETRACK_PASSWORD`, `N2YO_API_KEY` | Optional provider credentials. |
| `SEED_ADMIN_USERNAME`, `SEED_ADMIN_PASSWORD` | Development-only admin account seeded at Compose startup when the password is set, or by the explicit local seed command. |

Provider credentials and database/auth settings stay at the root. Frontend build inputs belong in `web/.env*` and must be public.

## Existing API and data behavior

Authentication uses bearer JWTs. `GET /health/live`, `GET /health/ready`, and `POST /api/auth/login` are public; other API routes require authentication, with `/api/admin/*` and configuration writes restricted to admins. Existing route groups include:

- Auth: `POST /api/auth/login`, `GET /api/auth/me`.
- Dashboard and records: `GET /api/dashboard/summary`, `GET /api/satellites`, satellite detail/history/anomalies/comparisons/latest-position routes.
- Orbital records: `POST /api/orbital/records/omm` and `/tle` archive exact submitted response text; `GET /api/orbital/records` lists validation, epoch, raw availability, fingerprint, and retrieval history. `/api/orbital/records/fetch/celestrak` retrieves OMM-field JSON for up to ten catalogue IDs.
- Pass planning: `GET/POST /api/orbital/stations`, `POST /api/orbital/predictions`, and `GET /api/orbital/predictions/{id}`.
- Ingestion: `POST /api/ingestion/run/demo`, `POST /api/ingestion/run/live`, `GET /api/ingestion/runs`.
- Providers and alerts: `GET /api/providers`, `GET /api/alerts`, `GET /api/alerts/{id}`.
- Admin: configuration, user administration, audit logs, and provider connection probes.
- Health: `/health/live` (process liveness) and `/health/ready` (database connectivity/readiness).

The full generated request/response contract is available from `/docs` and `/redoc`. Phase 2 adds format-neutral record IDs, exact raw response archives with SHA-256 hashes, immutable retrieval events, stations, and saved prediction inputs/results. Historical TLE records are backfilled without fabricating raw responses; older duplicate fetch times remain unavailable beyond the legacy aggregate count. The OMM-field JSON validator accepts only Earth/TEME/UTC/SGP4 metadata. If omitted by a provider, the documented compatibility defaults are `CLASSIFICATION_TYPE=U`, `EPHEMERIS_TYPE=0`, `ELEMENT_SET_NO=0`, `REV_AT_EPOCH=0`, `BSTAR=0`, and `MEAN_MOTION_DOT/MEAN_MOTION_DDOT=0`; required metadata is never guessed. Catalogue identifiers are strings in the new API, including numeric IDs beyond five digits. Raw OMM imports are limited to 1 MiB and 100 records per response; TLE imports are limited to 1 KiB. Existing TLE/risk API contracts remain compatible.

CelesTrak fetches use the documented GP JSON representation, two-hour cache reuse, a persistent one-request-per-two-hours cooldown, and a ten-object rolling daily limit; failed requests count against the cooldown. Its [usage policy](https://celestrak.org/usage-policy.php) says GP data updates every two hours, asks clients to avoid repeated downloads, and requires clients to stop on non-200 responses. A rate-limited or failed response is reported without retrying automatically.

Pass predictions use the frozen SGP4/WGS72 element model, saved WGS84 station coordinates, a transmitter/frequency reference, and nominal downlink. Station altitude is metres above the WGS84 ellipsoid. Range and range rate are station-relative; the displayed shift uses `f_rx = f_tx × c / (c + range_rate)` with positive range rate meaning receding. Predictions are calculations, not radio observations. Both supported run modes use PostgreSQL 16 in Docker; SQLite is reserved for tests.

The Pass Planner can freeze baseline, constant-offset, or curve-distortion lab profiles from a saved prediction. It maps the signed predicted Doppler offset in hertz onto a configured low-frequency lab base; the signal is not scaled by the satellite carrier ratio. Software synthetic jobs are labelled synthetic. Hardware mode requires two ESP32 serial ports and an independently started PostgreSQL worker (`uv run python -m app.jobs.worker`). It records device identities, firmware versions, commands, serial arrivals, raw counts, actual gate durations, derived frequencies, and quality flags. The worker takes a PostgreSQL advisory lock, uses a separate database session per job, and marks interrupted runs failed instead of replaying them. See `firmware/README.md` before connecting boards; DDS clock calibration, exact pins, electrical levels, and PCNT bench verification are still required.

The current propagator uses SGP4 and returns inertial TEME positions in km and velocities in km/s. Geographic map coordinates are derived through Skyfield; failed propagation is represented as unavailable with a reason, not as a fabricated position. TLE freshness is based on element epoch, not retrieval time. A detected data discrepancy is a reason to investigate, not proof of compromise or malicious intent. No false-positive/false-negative rate or real provider accuracy has been established.

Provider HTTP behavior is covered by mocked tests. A successful mock suite does not verify current live CelesTrak, Space-Track, or N2YO service behavior. The deterministic demo data exercises software branches only. It does not represent real hardware measurements or statistically representative orbital-data issues.

## Verification

```powershell
uv run python -m pytest
uv run alembic upgrade head
Set-Location web
npm ci
npm run lint
npm run build
```

The Phase 0 environment recorded one failure in `test_tampered_token_is_rejected`; it was not reproduced after resolving the root uv lock. The root suite passes **117 tests** after Phase 3 software implementation. See `plans/migration.md` for dated results and verification limits.

Phases 2 and 3 implement orbital record archive/history, pass/Doppler planning, lab profiles, persisted jobs, and the host hardware worker. Board calibration and the physical Phase 3 exit gate remain pending; evidence signatures, laboratory comparison, and optional SDR workflow remain later phases tracked in `plans/plan.md`, `plans/SSA-SDR-for-hardware-observation.md`, and `plans/ssa-report.md`.
