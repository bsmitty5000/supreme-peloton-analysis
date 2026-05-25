# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Setup

```powershell
# Activate the virtual environment (Windows)
.venv\Scripts\Activate.ps1

# Install dependencies
pip install -e .
```

Credentials are read from `.env` (loaded manually or via `python-dotenv`) or environment variables:
- `PELOTON_USERNAME` / `PELOTON_PASSWORD`

## Running the app

```powershell
# Install dependencies (including dev tools)
pip install -e ".[dev]"

# Sync workouts from Peloton API then analyze (plot metrics per workout)
python main.py

# Lint / format
ruff check .
ruff format .

# Tests
pytest
```

There is no CLI entrypoint yet (`cli/main.py` and `api/routes.py` are empty stubs).

## Architecture

The project fetches personal Peloton workout data, stores it locally, and runs analysis on it.

```
peloton/         — API client layer
  auth.py        — OAuth2 PKCE login against Auth0 (auth.onepeloton.com); caches token in peloton_token.json
  client.py      — PelotonClient: wraps auth + REST calls (workouts list, performance_graph, ride details)
  models.py      — Pydantic models for API responses (PerformanceData, Metric, Zone, etc.)
  utils.py       — classify_ride() → RideType (POWER_ZONE | SPRINT | UNKNOWN); require() helper

data/
  db.py          — PelotonDB: SQLite wrapper (peloton.db); tables: workouts, performance
                   save_workout() only persists POWER_ZONE and SPRINT rides (UNKNOWN is dropped)

peloton_analysis.py — PelotonAnalysis orchestrator
  sync()         — incremental fetch: gets workouts newer than latest DB entry, saves summary + performance_graph
  analyze()      — plots all stored workout metrics via matplotlib

analysis/        — stubs (base.py, power_zones.py, sprints.py, registry.py all empty)
api/             — stubs (routes.py empty)
cli/             — stubs (main.py empty)
notebooks/       — explore.ipynb for ad-hoc exploration
```

## Key design points

**Auth flow** — Peloton's old `POST /auth/login` is dead (403). Auth now uses OAuth2 + PKCE via Auth0. `peloton/auth.py` handles the full 6-step flow: PKCE pair generation → GET /authorize → POST credentials → hidden form parse or Location redirect → code extraction → POST /oauth/token. Tokens are cached in `peloton_token.json` (48-hour TTL); refresh is attempted before re-login.

**Incremental sync** — `PelotonAnalysis.sync()` calls `db.latest_workout_time()` and passes a `from` timestamp to `get_workouts_from_time()`. New workouts missing from the DB are fetched (performance graph only, not full workout detail) and saved. Only rides classified as POWER_ZONE or SPRINT are stored.

**Performance data shape** — `GET /api/workout/{id}/performance_graph?every_n=1` returns per-second arrays under `metrics[].values` keyed by `slug` (`output`, `heart_rate`, `cadence`, `speed`, `resistance`, `distance`). This is the primary analysis input, modeled by `PerformanceData`.

**SQLite storage** — raw JSON is stored as TEXT in both tables; `get_performance()` deserializes via `PerformanceData.model_validate()`. The `workouts` table stores `ride_type` as the `RideType` enum integer value.

## Token / credential files

`peloton_token.json` and `.env` contain secrets — both are (or should be) in `.gitignore`.
