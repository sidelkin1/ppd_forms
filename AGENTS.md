# AGENTS.md

This file provides guidance to AI agents working with code in this repository.

## Project Overview

PPD Forms (Типовые формы для отчетов ППД) — a FastAPI web service for generating standard reservoir pressure maintenance (PPD) reports. It loads data from PostgreSQL (local) and Oracle (OFM) databases, processes it via background workers, and produces CSV/Excel reports.

## Commands

```bash
# Install dependencies (all groups: web, worker, dev)
uv sync

# Run web server
uv run task uvicorn

# Run background worker
uv run task worker

# Run database migrations
uv run task migrate

# Generate a migration
uv run task makemigrations

# Initialize seed data
uv run task initialize

# Run tests (requires Docker for testcontainers)
uv run pytest

# Run a single test file
uv run pytest tests/unit/mapper/test_base_mapper.py

# Lint/format (via pre-commit or manually)
uv run pre-commit run --all-files
uv run ruff check app/ tests/
uv run ruff format app/ tests/
uv run mypy app/

# Run with Docker (full stack: DB, Redis, web, worker)
docker-compose --profile api -f docker-compose-local.yml up -d --build

# Run migrations via Docker
docker-compose --profile migration -f docker-compose-local.yml up -d --build
```

## Architecture

Two processes run simultaneously:
- **Web** (`app/main.py` → `init_api`) — FastAPI app serving REST endpoints and HTML pages via Jinja2 templates
- **Worker** (`app/worker.py` → `WorkerSettings`) — arq worker consuming jobs from Redis, executing report generation

### Layer Structure

```
app/
├── api/                  # Presentation layer
│   ├── config/           # API settings (auth, CORS)
│   ├── dependencies/     # FastAPI dependency injection providers
│   ├── endpoints/        # Route handlers (auth, database, excel, job, report, uneft, users)
│   ├── middlewares/      # Middleware setup
│   ├── models/           # API-specific models (auth: Token, User; files: FileExists)
│   └── utils/            # Validators
├── common/               # Shared config and path helpers (Paths, PathProvider)
├── core/                 # Business logic
│   ├── config/           # App-level settings (AppSettings, MmbSettings, WellTestDefaults)
│   ├── models/           # DTOs (incl. job/response envelopes), enums, schemas
│   ├── services/         # Domain services
│   │   ├── cron/         # Scheduled tasks (refresh tables, clean files)
│   │   ├── entrypoints/  # Job dispatch: WorkerContext, WorkRegistry, handlers/, DB init
│   │   └── reports/      # Report generation logic (profile, matbal, matrix, mmb, etc.)
│   └── utils/            # Process pool manager for CPU-bound work
└── infrastructure/       # Data access layer
    ├── db/
    │   ├── config/       # DB settings (PostgresSettings, OracleSettings)
    │   ├── dao/          # Data Access Objects
    │   │   ├── local/    # PostgreSQL DAOs (one per table, extends BaseDAO)
    │   │   ├── sql/       # Oracle/OFM DAOs + SQL querysets + DB reporters
    │   │   └── complex/   # Composite DAOs (initializers, loaders, reporters combining multiple sources)
    │   ├── factories/    # Session pool factories (async local, sync OFM)
    │   ├── mappers/      # Name-mapping system (field/reservoir/layer/GTM replacements)
    │   ├── migrations/   # Alembic migrations
    │   └── models/       # SQLAlchemy ORM models (local/ = PostgreSQL, ofm/ = Oracle reflected)
    ├── files/
    │   ├── config/       # CSV settings
    │   └── dao/          # File-based DAOs (csv/, excel/, reporters/)
    ├── log/               # Structured logging (structlog + rotating file handler)
    ├── redis/             # Redis/arq config, factories, DAO (ArqDAO, ScheduledJobsDAO)
    ├── wiring/            # Typed factories (SourceFactory, LoaderFactory, ReporterFactory, load_mappers)
    └── provider.py        # DbProvider — creates and manages session pools and typed sessions
```

### Key Patterns

- **WorkerContext & wiring factories** (`app/core/services/entrypoints/context.py`, `app/infrastructure/wiring/`): The worker stores a single typed `WorkerContext` in arq `ctx` (paths, process pool, configs, `DbProvider`, `SourceFactory`, `ReporterFactory`). `DbProvider` exposes typed session context managers (`local_session`, `ofm_session`, `redis`). `ReporterFactory` creates report DAOs directly from pools without holding idle sessions, and raises `OfmUnavailableError` when OFM is unavailable. `LoaderFactory(session, sources)` creates Excel/CSV/OFM loaders and seed initializers from lookup tables. Report services accept `(task, path, deps)` where `deps` is a small per-report frozen dataclass (or a single DAO).

- **WorkRegistry** (`app/core/services/entrypoints/registry.py`, `app/core/services/entrypoints/handlers/`): Registry mapping route strings (e.g. `"report:profile"`, `"excel:ns_ppd:refresh"`) to async handler functions registered by `handlers/{loads,reports,uneft}.py` via `register(registry)`. The worker's `perform_work` looks up `response.task.route_url` in this registry.

- **BaseDAO** (`app/infrastructure/db/dao/local/base.py`): Generic `BaseDAO[Model, DataModel]` with standard CRUD. Individual DAOs extend it with custom queries.

- **Mappers** (`app/infrastructure/db/mappers/`, `app/infrastructure/wiring/mappers.py`): Name-replacement system mapping OFM well/field/reservoir/layer/GTM names to local conventions. Loaded per task/load from Postgres replacement tables via `load_mappers()` / `WorkerContext.load_mappers()` into an immutable `ReplaceMappers` bundle and passed explicitly to loaders/initializers (via DTO normalizers in `app/infrastructure/db/mappers/normalizers.py`) and reporters. There is no startup initialization and no ORM `TypeDecorator`.

- **Config pattern**: All settings use `pydantic_settings.BaseSettings` reading from `.env` file. Factory functions (`get_postgres_settings`, `get_redis_settings`, etc.) are `@lru_cache`d singletons. Report defaults that vary per report (e.g. `get_well_test_defaults`) are read from `app/api/config/yaml/reports.yaml` via cached helpers instead of `.env`.

- **DTO/Schema split**: `app/core/models/dto/` contains internal data transfer objects used by workers, including the job envelope (`app/core/models/dto/responses/`: `BaseResponse`, `JobResponse`, `XxxResponse`) that is enqueued to arq and returned by the API. `app/core/models/schemas/` contains API request validation models. `app/api/models/` keeps API-specific response models that exist only for the HTTP layer: `auth/` (Token, User) and `files/` (FileExists).

### Data Flow

1. API endpoint creates a `TaskXxx` DTO and `JobStamp`, wraps in a typed `Response`
2. Response is enqueued to Redis via `ArqDAO.enqueue_task()`
3. Worker picks up job, calls `perform_work()` which dispatches to the registered handler via `WorkRegistry`
4. Handler reads `WorkerContext`, builds per-report `Deps` via `ReporterFactory` (or opens a session via `DbProvider` for loaders/Uneft), calls domain service
5. Domain service uses DAOs to query data, generates report files (CSV/Excel)
6. Job status tracked via arq's `Job` API; clients poll via REST or WebSocket

### Database

- **Local DB**: PostgreSQL (async, SQLAlchemy 2.0 + asyncpg). Models in `app/infrastructure/db/models/local/`. Migrations via Alembic at `app/infrastructure/db/migrations/`.
- **OFM DB**: Oracle (sync, oracledb). Models are auto-reflected at startup via `Reflected.prepare()`. The OFM connection is optional — if unavailable, OFM-related features degrade gracefully.

### Testing

- `tests/unit/` — unit tests (mappers, reports, schemas — no DB required)
- `tests/integration/` — integration tests using testcontainers (PostgreSQL + Redis containers)
- `tests/mocks/` — mock DAOs and factories (`SourceFactoryMock`, `ReporterFactoryMock`) for integration tests
- `tests/fixtures/` — test data and task fixtures
- Integration tests spin up real PostgreSQL and Redis containers via `testcontainers`

### Pre-commit Hooks

Runs ruff (lint: line-length=79, max-complexity=10) and ruff-format, plus trailing-whitespace, end-of-file-fixer, check-yaml and check-added-large-files. Migrations directory is excluded from formatting.

## Code Style

### Module layout

Order modules top-to-bottom, and never interleave the layers:

1. imports — stdlib, third-party, first-party, separated by blank lines;
2. module constants;
3. exception classes;
4. private functions (`_name`);
5. public functions.

Within the constants block, public names go before private ones. Keep constants at the top of the file even when they are only used near the bottom — do not declare them next to their first use.

Classes follow the same rule internally: private methods before public ones.
