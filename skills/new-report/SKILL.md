---
name: new-report
description: Step-by-step guide for implementing a new PPD report in this codebase. Use whenever the user asks to add a new report, create a report endpoint, generate Excel/CSV reports, or mentions report templates, querysets, or ARQ worker registration. Covers API contract, data layer, service/entrypoint, frontend, iterative refinement, and test coverage.
---

# New Report Implementation

Follow these 6 steps to add a new report. Replace `<report>` with the lowercase report name throughout.

## Budget per step

| Step | Layer Group | What you build |
|------|-------------|----------------|
| 1. API contract | Enum → Schema → DTO → Response → Endpoint | Typed request/response, validation, route registration |
| 2. Data | Queryset → Reporter → ReporterFactory | SQL queries + DAO wired into `ReporterFactory` |
| 3. Service + Entrypoint | Service (`Deps` + report) → Handlers Registry | Business logic + background worker dispatch |
| 4. Frontend | YAML → Jinja2 → JS | HTML form for parameter input |
| 5. Refinement | Iterate as needed | Additional params, templates, enums |
| 6. Quality | Tests + mocks + fixtures | Integration tests with mock DAOs |

---

## Step 1. API Contract

Goal: API accepts a request and returns a typed response.

### Create

#### `app/core/models/schemas/<report>_params.py`

Pydantic model for input parameters. Always use `extra="forbid"`:

```python
from pydantic import BaseModel, ConfigDict

from app.core.models.dto import UneftFieldDB, UneftReservoirDB


class XxxParams(BaseModel):
    field: UneftFieldDB
    reservoir: UneftReservoirDB
    well: str

    model_config = ConfigDict(extra="forbid")
```

#### `app/core/models/dto/tasks/<report>.py`

Task DTO. Inherits `TaskReport` (which provides `name: ReportName` and a `filename_prefix` property) with `task_id` and `route_fields`:

```python
from datetime import date

from app.core.models.dto.db.field_list import UneftFieldDB
from app.core.models.dto.db.reservoir_list import UneftReservoirDB
from app.core.models.dto.tasks.report import TaskReport
from app.core.models.enums import TaskId


class TaskXxx(
    TaskReport, task_id=TaskId.report, route_fields=["task_id", "name"]
):
    field: UneftFieldDB
    reservoir: UneftReservoirDB
    well: str
    date_from: date
    date_to: date
```

Key contract: `route_fields=["task_id", "name"]` → `route_url = "report:xxx"` → matches `registry.add("report:xxx")(create_xxx_report)` in Step 3.

> `TaskId` does **not** need a new value — all reports reuse `task_id=TaskId.report`.
>
> `TaskReport` provides `name: ReportName` (auto-populated — do **not** redeclare in subclass) and a `filename_prefix` property (defaults to `self.name.value`). Override `filename_prefix` for custom file naming, e.g. `TaskOwcResp` returns `"{field}_{reservoir}_{well}"`. The prefix propagates to `JobStamp.prefix` → `file_id` via `ReportResponse.propagate_prefix`.

> Validation lives **only** in the Schema layer — DTOs trust pre-validated data. Common patterns:
> - `Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True)]` — normalize strings
> - `PositiveFloat`, `PositiveInt` — type-level constraints
> - `@field_validator("well", mode="after")` — custom single-field transforms
> - `@model_validator(mode="after")` — cross-field checks (e.g. date ordering)
>
> See `app/core/models/schemas/owc_resp_params.py` and `matrix_effect.py` for full examples.

### Edit

- **`app/core/models/enums/report_name.py`** — add value:
  ```python
  xxx = "xxx"
  ```

- **`app/core/models/dto/__init__.py`** — add import:
  ```python
  from .tasks.xxx import TaskXxx
  ```

- **`app/core/models/schemas/__init__.py`** — add import:
  ```python
  from .xxx_params import XxxParams
  ```

- **`app/core/models/dto/responses/task.py`** — add Response type (import `TaskXxx` from its own module at the top of the file):
  ```python
  XxxResponse = ReportResponse[TaskXxx]
  ```

- **`app/core/models/dto/responses/__init__.py`** — add export:
  ```python
  from .task import XxxResponse
  ```

- **`app/core/models/dto/__init__.py`** — add `XxxResponse` to the `from .responses.task import (...)` block; endpoints import the envelope from this flat path.

- **`app/api/endpoints/report.py`** — add endpoint.

    > **Note:** The catch-all `POST /{name}` endpoint accepts **only** a report name (no parameters) — it creates `TaskReport(name=name)`. Most reports need custom parameters and require a dedicated endpoint like the one below. See existing dedicated endpoints (`/profile`, `/opp_per_year`, `/matrix`, `/owc_resp`, etc.) for reference.

    Add imports at top:
    ```python
    from app.core.models.dto import TaskXxx, XxxResponse
    from app.core.models.enums import ReportName
    from app.core.models.schemas import XxxParams
    ```

    Add route:
    ```python
    @router.post(
        "/xxx",
        status_code=status.HTTP_201_CREATED,
        response_model=XxxResponse,
        response_model_exclude_none=True,
    )
    async def generate_xxx_report(
        params: XxxParams,
        user: UserDep,
        redis: RedisDep,
        job: NewJobDep,
    ):
        task = TaskXxx(
            name=ReportName.xxx,
            field=params.field,
            reservoir=params.reservoir,
            well=params.well,
            date_from=params.date_from,
            date_to=params.date_to,
        )
        response = XxxResponse(task=task, job=job)
        await redis.enqueue_task(response, user.username)
        return response
    ```

---

## Step 2. Data

Goal: query data from OFM (Oracle) or local PostgreSQL via SQLAlchemy selects wrapped in a Reporter DAO.

### Create

#### `app/infrastructure/db/dao/sql/reporters/querysets/<report>/__init__.py`

Exports `select_*` functions from submodules:

```python
from .properties import select_properties
```

#### `app/infrastructure/db/dao/sql/reporters/querysets/<report>/properties.py`

SQLAlchemy `Select` returning data for one DataFrame:

```python
from sqlalchemy import bindparam, select
from sqlalchemy.sql.expression import Select

from app.infrastructure.db.models.ofm.reflected import WellHdr, ...


def select_properties() -> Select:
    return select(
        bindparam("field_id").label("field_id"),
        bindparam("well").label("well"),
        WellHdr.well_name.label("branch"),
        ...
    ).where(
        WellHdr.uwi == ...,
        ...
    )
```

Rules:
- One function → one DataFrame
- Multiple data sets (e.g. properties + depths) → one file per query
- Use `bindparam("...")` for parameters passed from the service
- Table models for data from OFM (Oracle) come from `app.infrastructure.db.models.ofm.reflected`
- Table models for data from local PostgreSQL come from `app.infrastructure.db.models.local`

> Helper queries (e.g. `select_well_branch`, `select_water_density`) can live in separate files inside the same `querysets/<report>/` package and be imported by the main query file.

#### `app/infrastructure/db/dao/sql/reporters/<report>.py`

Reporter class with typed query methods. Extends `OfmBaseDAO` — store compiled querysets as private attributes and delegate to `self._query_all(...)` (for multi-query `read_all`) or `self._perform_query(...)` (for single-query `read_*`):

```python
import pandas as pd
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.db.dao.sql.reporters.ofm import OfmBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import xxx


class XxxReporter(OfmBaseDAO):
    def __init__(self, pool: sessionmaker[Session]) -> None:
        super().__init__(pool)
        self._props = xxx.select_properties()

    async def read_all(
        self,
        *,
        field_id: int,
        reservoir_id: int,
        well: str,
    ) -> dict[str, pd.DataFrame]:
        params = {
            "field_id": field_id,
            "reservoir_id": reservoir_id,
            "well": well,
        }
        return await self._query_all({"props": (self._props, params)})
```

Local single-query reporter extends `LocalBaseDAO` and calls `self._perform_query(...)`:

```python
from datetime import date

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.db.dao.sql.reporters.local import LocalBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import xxx


class XxxReporter(LocalBaseDAO):
    def __init__(self, pool: async_sessionmaker[AsyncSession]) -> None:
        super().__init__(pool)
        self._props = xxx.select_properties()

    async def read_props(
        self, *, date_from: date, date_to: date
    ) -> pd.DataFrame:
        return await self._perform_query(
            self._props, {"date_from": date_from, "date_to": date_to}
        )
```

### Edit

- **`app/infrastructure/db/dao/sql/reporters/__init__.py`** — add export:
  ```python
  from .xxx import XxxReporter
  ```

- **`app/infrastructure/wiring/reporters.py`** — add a typed factory method on `ReporterFactory`. Choose the pool helper based on data source:
  ```python
  # For OFM (Oracle) reporters:
  def xxx(self) -> db_reporters.XxxReporter:
      return db_reporters.XxxReporter(self._ofm())

  # For local (PostgreSQL) reporters:
  def xxx(self) -> db_reporters.XxxReporter:
      return db_reporters.XxxReporter(self._local())
  ```

    > `self._ofm()` raises `OfmUnavailableError("OFM недоступен")` when Oracle is unavailable; `self._local()` raises `RuntimeError` if local pool is missing.
    >
    > For composite reporters (e.g. `isobar`, `well_test`, `mmb`, `matrix`), compose helper methods on `ReporterFactory`. In mixed OFM + local methods, resolve the OFM dependency first so missing OFM raises `OfmUnavailableError` consistently.

---

## Step 3. Service + Entrypoint

Goal: business logic and ARQ worker registration.

### Create

#### `app/core/services/reports/<report>.py`

Define a frozen `XxxDeps` dataclass at the top of the module (after constants/exceptions, before private functions, per `AGENTS.md`) and an async `xxx_report(task, path, deps)` function:

```python
from dataclasses import dataclass
from pathlib import Path
from shutil import make_archive

from app.core.models.dto import TaskXxx
from app.core.utils.process_pool import ProcessPoolManager
from app.infrastructure.db.dao.sql.reporters import XxxReporter


@dataclass(frozen=True, slots=True)
class XxxDeps:
    dao: XxxReporter
    pool: ProcessPoolManager


async def xxx_report(task: TaskXxx, path: Path, deps: XxxDeps) -> None:
    dfs = await deps.dao.read_all(
        field_id=task.field.id,
        reservoir_id=task.reservoir.id,
        well=task.well,
    )
    dfs["props"].to_excel(path / "xxx.xlsx")
    make_archive(str(path), "zip", root_dir=path)
```

> If a report has only one dependency (just `dao`, no `pool` or templates), omit the `Deps` dataclass and use `async def xxx_report(task: TaskXxx, path: Path, dao: XxxReporter) -> None:` (see `fnv.py`, `compensation.py`).
>
> For single-file reports you may return the file directly without `make_archive`.

For Excel with a template:

```python
import openpyxl
from openpyxl.writer.excel import save_workbook


def _fill_calculator(ws, props):
    ws["B1"].value = props["field"].item()
    ...


def _process_calculator(dfs, path, template):
    wb = None
    try:
        wb = openpyxl.load_workbook(template)
        _fill_calculator(wb["Sheet1"], dfs["props"])
        save_workbook(wb, path / template.name)
    finally:
        if wb is not None:
            wb.close()
```

For parallel template writing:

```python
import asyncio

async with asyncio.TaskGroup() as tg:
    tg.create_task(deps.pool.run(_process_calculator, dfs, path, template1))
    tg.create_task(deps.pool.run(_process_analytics, dfs, path, template2))
make_archive(str(path), "zip", root_dir=path)
```

### Edit

- **`app/core/services/reports/__init__.py`** — export both `XxxDeps` and `xxx_report` (and add them to `__all__`):
  ```python
  from .xxx import XxxDeps, xxx_report
  ```

- **`app/core/services/entrypoints/handlers/reports.py`** — add handler and register it in `register()`.
  Add imports (`XxxResponse` into `app.core.models.dto`, `XxxDeps` and `xxx_report` into `app.core.services.reports`):
  ```python
  from app.core.models.dto import XxxResponse
  from app.core.services.reports import XxxDeps, xxx_report
  ```

  Add handler:
  ```python
  async def create_xxx_report(
      response: XxxResponse, ctx: dict[str, Any]
  ) -> None:
      wc = get_context(ctx)
      deps = XxxDeps(dao=wc.reporters.xxx(), pool=wc.pool)
      await xxx_report(response.task, wc.result_dir(response.job), deps)
  ```

  Register the route in `register(registry: WorkRegistry)` at the bottom of `handlers/reports.py`:
  ```python
  registry.add("report:xxx")(create_xxx_report)
  ```
  (Use `registry.add_many(...)` for reports parameterized by a mode enum like `LossMode`.)

  If Excel templates or uploaded files are needed:
  ```python
  deps = XxxDeps(
      template=wc.data_dir / "xxx_template.xlsx",
      dao=wc.reporters.xxx(),
      pool=wc.pool,
  )
  await xxx_report(response.task, wc.result_dir(response.job), deps)
  ```

> **Important ordering**: Always construct `deps` (calling `wc.reporters.xxx()` and checking uploaded files) **before** calling `wc.result_dir(response.job)`. Otherwise an `OfmUnavailableError` or `FileNotFoundError` leaves an empty result directory on disk.
>
> **No idle DB sessions**: `wc.reporters` creates reporters directly from SQLAlchemy pools without opening sessions upfront — do not open `wc.provider.local_session()` / `ofm_session()` in report handlers.

---

## Step 4. Frontend

Goal: HTML form for parameter input in the web interface.

### Edit

> Naming conventions:
> - Jinja2 macro: `form_xxx` where `xxx` is the report path, e.g. `form_owc_resp`
> - JS loader function: `loadXxx` in camelCase derived from report path, e.g. `loadOwcResp`

#### `app/api/config/yaml/reports.yaml`

Add a section for the report form. Simple fields as strings, dropdowns as arrays:

```yaml
- title: Report display title (Russian)
  path: xxx
  # ... form fields (field, reservoir, well, etc.) ...
  my_param: Parameter label
  my_select:
  - text: --Select--
    value: --
    selected: true
  - text: Option 1
    value: option_1
  description: Report description (shown below the form)
```

#### `app/templates/reports/macros/forms.html`

Each form is a Jinja2 macro with signature `(report, button_text, button_func)`. The macro must end with `{{ spinner_button(report.path, button_text, button_func) }}` to render the submit button with loading spinner. Import shared macros at the top of the file:

```html
{% from "/macros/forms.html" import date_range, spinner_button %}

{% macro form_xxx(report, button_text, button_func) %}
```

HTML markup for new fields. ID format: `{report.path}{PascalCase}`:

```html
<!-- input[number] -->
<div class="form-floating mb-3">
    <input type="number" class="form-control" id="{{ report.path }}MyParam"
           name="my_param" placeholder>
    <label for="{{ report.path }}MyParam">Parameter label</label>
</div>

<!-- select with cascade fetch -->
<select class="form-select mb-3" id="{{ report.path }}Fields"
        onchange="fetchReservoirs('{{ report.path }}', 'reservoirs')">
    {% for option in report.fields %}
        <option value="{{ option.value }}"
                {% if option.selected %}selected{% endif %}>
            {{ option.text }}
        </option>
    {% endfor %}
</select>

<!-- plain select -->
<select class="form-select mb-3" id="{{ report.path }}MySelect">
    {% for option in report.my_select %}
        <option value="{{ option.value }}"
                {% if option.selected %}selected{% endif %}>
            {{ option.text }}
        </option>
    {% endfor %}
</select>

<!-- file input -->
<div class="mb-3">
    <label class="form-check-label" for="{{ report.path }}Wells">{{ report.wells }}</label>
    <input type="file" class="form-control" id="{{ report.path }}Wells" name="file"/>
</div>

<!-- input[date] -->
<div class="form-floating mb-3">
    <input type="date" class="form-control" id="{{ report.path }}OnDate"
           name="on_date" placeholder>
    <label for="{{ report.path }}OnDate">As of date</label>
</div>

{{ spinner_button(report.path, button_text, button_func) }}
{% endmacro %}
```

#### `app/static/javascript/reports/load.js`

JS function to collect fields and send the request:

```javascript
async function loadXxx(reportName) {
  const fieldSelect = document.getElementById(`${reportName}Fields`);
  const field = fieldSelect.selectedOptions[0];
  const reservoir = document.getElementById(`${reportName}Reservoirs`).selectedOptions[0];
  const well = document.getElementById(`${reportName}Well`).value;
  const myParam = document.getElementById(`${reportName}MyParam`).value;
  const mySelect = document.getElementById(`${reportName}MySelect`).value;
  const onDate = document.getElementById(`${reportName}OnDate`).value;

  const loader = document.getElementById(`${reportName}Status`);
  const button = document.getElementById(`${reportName}Button`);
  const alert = document.getElementById(`${reportName}Danger`);
  const success = document.getElementById(`${reportName}Success`);
  loader.classList.remove("d-none");
  button.classList.add("disabled");
  alert.classList.add("d-none");
  success.classList.add("d-none");

  const url = `/reports/${reportName}`;
  const data = {
    field: { id: parseInt(field.value), name: field.text },
    reservoir: { id: parseInt(reservoir.value), name: reservoir.text },
    well: well,
    my_param: myParam,
    my_select: mySelect,
    on_date: onDate,
  };

  const result = await assignWork(reportName, url, data);
  if (result) {
    await checkStatus(
      reportName,
      result.job.job_id,
      `/reports/${result.job.file_id}/zip`,
    );
  }

  loader.classList.add("d-none");
  button.classList.remove("disabled");
}
```

If the report requires file uploads (e.g. wells list):

```javascript
async function loadXxx(reportName) {
  const wellsFile = document.getElementById(`${reportName}Wells`).files[0];

  const loader = document.getElementById(`${reportName}Status`);
  const button = document.getElementById(`${reportName}Button`);
  const alert = document.getElementById(`${reportName}Danger`);
  const success = document.getElementById(`${reportName}Success`);
  loader.classList.remove("d-none");
  button.classList.add("disabled");
  alert.classList.add("d-none");
  success.classList.add("d-none");

  const files = await sendReportFiles(reportName, [wellsFile], "/excel/");
  if (files) {
    const url = `/reports/${reportName}`;
    const data = {
      wells: files[0] ? files[0].filename : null,
    };
    const result = await assignWork(reportName, url, data);
    if (result) {
      await checkStatus(
        reportName,
        result.job.job_id,
        `/reports/${result.job.file_id}/zip`,
      );
    }
  }

  loader.classList.add("d-none");
  button.classList.remove("disabled");
}
```

---

## Step 5. Refinement

Iterative step. Common patterns:

### Adding a new parameter

1. **Schema** — new field with validation in `<report>_params.py`
2. **DTO** — new field in `TaskXxx`
3. **Endpoint** — pass `params.xxx` into `TaskXxx(...)`
4. **Service** — use in calculations
5. **Queryset** — if new DB data needed, add `bindparam` or a new query
6. **Frontend** — field in `forms.html` + collection in `load.js` + label in `reports.yaml`

### Adding an Excel template/sheet

1. Place `.xlsx` template in `data_dir`
2. Service — fill function `_fill_xxx(ws, df)` + call `_process_xxx`
3. Entrypoint — pass `wc.data_dir / "template.xlsx"` via `XxxDeps`
4. If >1 sheet — use `asyncio.TaskGroup` for parallel save

### Adding a new enum

1. Create/extend enum in `app/core/models/enums/`
2. Add field to Schema, DTO, Endpoint
3. Add `<select>` in forms (yaml + html + js)

---

## Step 6. Quality

Goal: tests, mocks, fixtures.

### Create

#### `tests/mocks/reporters.py` — mock Reporter

Add a stub class overriding the exact typed keyword-only method signature of `XxxReporter` (`read_all` or `read_*`):

```python
import pandas as pd
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.db.dao.sql.reporters import XxxReporter


class XxxMock(XxxReporter):
    def __init__(self, pool: sessionmaker[Session] | None = None) -> None:
        pass

    async def read_all(
        self,
        *,
        field_id: int,
        reservoir_id: int,
        well: str,
    ) -> dict[str, pd.DataFrame]:
        return {
            "props": pd.DataFrame({
                "field": [f"F{field_id}"],
                "reservoir": [f"R{reservoir_id}"],
                "well": [well],
                ...
            }),
        }
```

#### `tests/mocks/factories.py` — mock `ReporterFactory`

Override the factory method on `ReporterFactoryMock`:

```python
def xxx(self) -> db_reporters.XxxReporter:
    return XxxMock(self._ofm_pool)
```

#### `tests/fixtures/task_fixtures.py` — Schema + Task fixtures

Add both a schema fixture (for API request body) and a task fixture (for expected response):

```python
@pytest.fixture
def xxx():
    return XxxParams(
        field=FIELD,
        reservoir=RESERVOIR,
        well="TEST",
    )


@pytest.fixture
def task_xxx():
    return TaskXxx(
        name=ReportName.xxx,
        field=FIELD,
        reservoir=RESERVOIR,
        well="TEST",
    )
```

> Use shared constants `FIELD = UneftFieldDB(id=1, name="F1")` and `RESERVOIR = UneftReservoirDB(id=1, name="R1")` already defined in the fixtures file.

### Edit

#### `tests/integration/api/test_reports.py` — API endpoint test

```python
@pytest.mark.parametrize("task", ["task_xxx"])
@pytest.mark.asyncio(scope="session")
async def test_generate_xxx_report(client, task, request, arq_redis):
    xxx = request.getfixturevalue("xxx")
    task_report = request.getfixturevalue(task)
    resp = await client.post(
        "/api/v1/reports/xxx", json=xxx.model_dump(mode="json")
    )
    assert resp.is_success
    data = resp.json()
    assert data["task"] == task_report.model_dump(
        mode="json", exclude_none=True
    )
```

#### `tests/integration/test_reports.py` — service test

```python
from app.core.services.reports import XxxDeps, xxx_report


@pytest.mark.asyncio(scope="session")
async def test_xxx_report(reporters, process_pool, tmp_path, task_xxx):
    await xxx_report(
        task_xxx,
        tmp_path,
        XxxDeps(dao=reporters.xxx(), pool=process_pool),
    )
    assert Path(f"{tmp_path}.zip").exists()
```

#### `tests/unit/entrypoints/test_registry.py` — route snapshot

Add `"report:xxx"` to `_EXPECTED_ROUTES` and increment the route count in `test_registry_matches_snapshot` (otherwise the snapshot test fails).

#### `tests/unit/wiring/test_factories.py` — factory guard test

Add `("xxx", (...))` to `test_reporter_factory_raises_without_ofm_pool` (for OFM/mixed reports) or `test_reporter_factory_raises_without_local_pool` (for PostgreSQL-only reports).

#### `tests/integration/api/conftest.py` — register fixtures

```python
from tests.fixtures.task_fixtures import xxx, task_xxx
```

---

## Commit order

```
1. feat(report): add xxx report endpoint          ← Step 1
2. feat(report): add xxx report data layer        ← Step 2
3. feat(report): generate xxx xlsx report         ← Step 3
4. feat(report): add xxx frontend form            ← Step 4
5. feat(report): add Y to xxx report              ← Step 5 (optional iteration)
6. fix(report): address code review findings      ← Step 6a
7. test(reports): update xxx report fixtures      ← Step 6b
```

---

## File map

Legend: ✚ create, ✎ edit.

```
app/
├── api/
│   ├── config/yaml/reports.yaml              ✎
│   └── endpoints/report.py                   ✎
├── core/
│   ├── models/
│   │   ├── dto/
│   │   │   ├── __init__.py                   ✎
│   │   │   ├── responses/
│   │   │   │   ├── __init__.py               ✎
│   │   │   │   └── task.py                   ✎
│   │   │   └── tasks/<report>.py             ✚
│   │   ├── enums/
│   │   │   └── report_name.py                ✎
│   │   └── schemas/
│   │       ├── __init__.py                   ✎
│   │       └── <report>_params.py            ✚
│   └── services/
│       ├── entrypoints/handlers/reports.py   ✎
│       └── reports/
│           ├── __init__.py                   ✎
│           └── <report>.py                   ✚
├── infrastructure/
│   ├── db/dao/sql/reporters/
│   │   ├── __init__.py                       ✎
│   │   ├── <report>.py                       ✚
│   │   └── querysets/<report>/
│   │       ├── __init__.py                   ✚
│   │       └── properties.py                 ✚
│   └── wiring/reporters.py                   ✎
├── static/javascript/reports/load.js         ✎
└── templates/reports/macros/forms.html       ✎

tests/
├── fixtures/task_fixtures.py                 ✎
├── integration/
│   ├── api/
│   │   ├── conftest.py                       ✎
│   │   └── test_reports.py                   ✎
│   └── test_reports.py                       ✎
├── mocks/
│   ├── factories.py                          ✎
│   └── reporters.py                          ✎
└── unit/
    ├── entrypoints/test_registry.py          ✎
    └── wiring/test_factories.py              ✎
```

---

## Important conventions

- **`route_fields` determines dispatch**: `route_fields=["task_id", "name"]` with `name=ReportName.xxx` produces `route_url = "report:xxx"`, which must be registered in `app/core/services/entrypoints/handlers/reports.py` (`register()`) and mirrored in `tests/unit/entrypoints/test_registry.py`.
- **DTOs inherit `TaskReport`**, not `TaskBase`. `TaskReport` provides `name: ReportName` and `filename_prefix` (default: `self.name.value`). Override `filename_prefix` for custom file naming (e.g. `TaskOwcResp` overrides it to `"{field}_{reservoir}_{well}"`).
- **`ReportResponse`** (not `BaseResponse`) is used for all report response aliases. Its `propagate_prefix` validator copies `task.filename_prefix` → `job.prefix` → `file_id`.
- **`OfmBaseDAO`** in `app/infrastructure/db/dao/sql/reporters/ofm.py` is the base class for OFM reporters. Study an existing reporter (e.g. `profile.py`, `matbal.py`) before implementing.
- **`ReporterFactory` & `WorkerContext`**: `ReporterFactory` (`app/infrastructure/wiring/reporters.py`) builds report DAOs directly from pools and raises `OfmUnavailableError` when OFM is unavailable. Handlers read `wc = get_context(ctx)`, build `XxxDeps` before calling `wc.result_dir(response.job)`, and pass `(task, path, deps)` to the service.
- **Always read existing similar files before writing new ones** — mimic patterns for imports, naming, and structure.
- **Frontend ID convention**: `{report.path}{Suffix}` where `Suffix` starts with uppercase, e.g. `owc_respFields`, `profileWell`.
- Prefer `make_archive(str(path), "zip", root_dir=path)` for final output bundling.
