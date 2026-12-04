# Новые источники радиуса скважины и даты последнего ГРП в отчете owc_resp

## Overview

Расширить выгрузку свойств скважины отчета `owc_resp` (`select_properties()`) двумя новыми источниками из Oracle/OFM:

1. **Радиус скважины (`well_radius`)**: приоритетно брать половину внутреннего диаметра из `UDMURTNEFT_N.WELL_FACILITY` (`INNER_DIAMETER / 2` при `FACILITY_GRP = 3730`), с откатом на существующий источник `_select_well_radius()` из `UDMURTNEFT_N.WELL_HDR_PTY` через `COALESCE`.
2. **Дата последнего ГРП (`latest_frac_date`)**: выбирать `MAX(END_DATE)` из `UDMURTNEFT_N.WELL_EVENTS` для выбранного ствола (`UWI`), пласта (`RESERVOIR_ID = select_well_reservoir_id()`), событий `DESCRIPTION IN ('GTT', 'GTM_DB')`, типа `UDMURTNEFT_N.DG_DES(EVENT_TYPE) LIKE '%ГРП%'` и даты `END_DATE <= on_date`.

В Excel-шаблоне `rn_vega_template.xlsx` (лист «Интерпретация», формируется только для `WellTest.complex`) заполнять ячейки ГРП:

- `C22` («Дата ГРП») — дата `latest_frac_date` (как Excel-дата), если не `None`, иначе оставить пустой;
- `C21` («Пласты с ГРП») — пометка `н/д` жирным красным (`_write_no_data`), если `latest_frac_date` не `None` (информация о пластах с ГРП пока не извлекается из OFM и требует ручного заполнения), иначе оставить пустой.

## Context

- **Files involved:**
  - `app/infrastructure/db/models/ofm/udmurtneft_n.py` — отражаемые ORM-модели схемы `udmurtneft_n` (добавить `WellFacility` и `WellEvents`).
  - `app/infrastructure/db/dao/sql/reporters/querysets/owc_resp/properties.py` — запрос `select_properties()` и приватные скалярные подзапросы.
  - `app/core/services/reports/owc_resp.py` — заполнение `rn_vega_template.xlsx` (`_fill_rn_vega`), константы ячеек и запись `н/д`.
  - `tests/mocks/reporters.py` — `OwcRespMock` для интеграционных тестов отчета.
  - `tests/mocks/holder.py` — фабрика `HolderMock.owc_resp_reporter`.
  - `tests/integration/test_reports.py` — интеграционные тесты отчета `owc_resp`, включая контроль отсутствия незаполненных ячеек (`test_owc_resp_report_has_no_empty_cells`).
  - `docs/app/reports/owc_resp.md` — техническая документация отчета `owc_resp`.
- **Related patterns:**
  - Приоритет источников через `func.coalesce(select_water_density(), ResPty.water_density)` и агрегация дубликатов через `func.max(...)` в `app/infrastructure/db/dao/sql/reporters/querysets/owc_resp/properties.py`.
  - Разрешение пласта ствола через `select_well_reservoir_id()` в `app/infrastructure/db/dao/sql/reporters/querysets/owc_resp/well_reservoir.py`.
  - Запись отсутствующих значений жирным красным `_write_no_data()` и запись Excel-даты (`pd.Timestamp(...).date()`) в `app/core/services/reports/owc_resp.py`.
  - Явное объявление первичных ключей у reflected-таблиц без PK в Oracle (`WellOrapMd`, `TmpWellOpOis2`, `TmpWellNgOis2` в `udmurtneft_n.py`).
  - Порядок слоев в модулях из `AGENTS.md`: импорты → константы (публичные, затем приватные) → исключения → приватные функции → публичные функции.
- **Dependencies:**
  - Новых Python-зависимостей не требуется.
  - Для реального прогона SQL-запросов и рефлексии против Oracle/OFM используется thick-режим `oracledb` внутри Docker-контейнера на базе `worker.Dockerfile` (`oraclelinux:8` с Oracle Instant Client) и параметры подключения из `.env`.
- **Уточнения (подтверждены в диалоге):**
  - `WELL_FACILITY.INNER_DIAMETER` делится пополам (`INNER_DIAMETER / 2`) перед `COALESCE` с `_select_well_radius()`, так как хранит диаметр в тех же единицах, что и радиус в `WELL_HDR_PTY`.
  - Дата последнего ГРП ограничивается датой исследования (`WELL_EVENTS.END_DATE <= on_date`).

## Development Approach

- **Testing approach**: Regular — реализация, затем проверка и тесты.
- Выполнять задачи последовательно и полностью завершать каждую перед переходом к следующей.
- **Не писать unit-тесты на компиляцию SQLAlchemy-запросов** и не имитировать отраженные столбцы OFM: все таблицы схемы `udmurtneft_n` используют `DeferredReflection`. Вместо этого после каждой задачи выполнять реальный прогон против Oracle/OFM через контейнер `oraclelinux:8` (`worker.Dockerfile`).
- Для логики формирования Excel (`rn_vega_template.xlsx`) расширять существующие интеграционные тесты в `tests/integration/test_reports.py` с `OwcRespMock`.
- **CRITICAL: every task MUST include new/updated tests** (для SQL-задачи это реальный прогон на Oracle/OFM + прогон существующего `uv run pytest`; для задачи Excel — новые и обновленные интеграционные тесты + прогон на реальных данных Oracle/OFM).
- **CRITICAL: all tests must pass before starting next task**.
- Не изменять бинарный шаблон `data/rn_vega_template.xlsx` (ячейка `C22` уже имеет формат даты `mm-dd-yy`, оформление `C21` применяется кодом через `_write_no_data`).

## Implementation Steps

### Task 1: Добавить OFM-модели и новые подзапросы в `select_properties()`

**Files:**
- Modify: `app/infrastructure/db/models/ofm/udmurtneft_n.py`
- Modify: `app/infrastructure/db/dao/sql/reporters/querysets/owc_resp/properties.py`

- [x] Добавить отражаемые модели `WellFacility` (`__tablename__ = "well_facility"`) и `WellEvents` (`__tablename__ = "well_events"`) со схемой `udmurtneft_n` в `app/infrastructure/db/models/ofm/udmurtneft_n.py`. Проверить через контейнер `oraclelinux:8` (`worker.Dockerfile`), есть ли у таблиц первичные ключи в Oracle; если у какой-либо таблицы PK нет, объявить составной `primary_key=True` по ключевым колонкам (по аналогии с `WellOrapMd` и `TmpWellOpOis2`).
- [x] В `app/infrastructure/db/dao/sql/reporters/querysets/owc_resp/properties.py` добавить в блок констант вверху модуля: `_WELL_FACILITY_GRP = 3730` (сверить фактический тип колонки `FACILITY_GRP` в Oracle — `NUMBER` или `VARCHAR2` — и при необходимости привести тип литерала), `_FRAC_EVENT_DESCRIPTIONS = ("GTT", "GTM_DB")`, `_FRAC_EVENT_MASK = "%ГРП%"`.
- [x] Реализовать приватный скалярный подзапрос `_select_facility_radius()` по `WellFacility`:
  - фильтрация: `WellFacility.uwi == WellHdr.uwi`, `WellFacility.facility_grp == _WELL_FACILITY_GRP`;
  - выражение: `func.max(WellFacility.inner_diameter) / 2` (исключает `ORA-01427` при дубликатах и переводит диаметр в радиус);
  - `.scalar_subquery().correlate(WellHdr)`.
- [x] В `select_properties()` заменить `_select_well_radius().label("well_radius")` на `func.coalesce(_select_facility_radius(), _select_well_radius()).label("well_radius")`.
- [x] Реализовать приватный скалярный подзапрос `_select_latest_frac_date()` по `WellEvents`:
  - агрегация: `func.max(WellEvents.end_date)`;
  - фильтрация: `WellEvents.uwi == WellHdr.uwi`, `WellEvents.reservoir_id == select_well_reservoir_id()`, `WellEvents.description.in_(_FRAC_EVENT_DESCRIPTIONS)`, `func.udmurtneft_n.dg_des(WellEvents.event_type).like(_FRAC_EVENT_MASK)`, `WellEvents.end_date <= bindparam("on_date")`;
  - `.scalar_subquery().correlate(WellHdr)`.
- [x] Добавить `_select_latest_frac_date().label("latest_frac_date")` в список колонок `select_properties()`.
- [x] Выполнить реальный прогон на Oracle/OFM через Docker-контейнер на базе `worker.Dockerfile` (`oraclelinux:8` с Oracle Instant Client и `--env-file .env`):
  - подтвердить успешную рефлексию `app.infrastructure.db.models.ofm.setup(get_oracle_settings())` и проверить имена/типы колонок `WELL_FACILITY` и `WELL_EVENTS`;
  - прогнать `OwcRespReporter` (`select_properties()`) на реальных скважинах из OFM: (1) с записью в `WELL_FACILITY` (`FACILITY_GRP = 3730`) — убедиться, что `well_radius == INNER_DIAMETER / 2` и сопоставим по единицам с `WELL_HDR_PTY`; (2) без `WELL_FACILITY`, но с `WELL_HDR_PTY` — подтвердить откат на `_select_well_radius()`; (3) с ГРП до `on_date` (и, при наличии в БД, с ГРП после `on_date`) — подтвердить `MAX(END_DATE) <= on_date`; (4) без ГРП — подтвердить `latest_frac_date is None`/`NaT` без потери строки свойств.
- [x] Запустить `uv run pytest` — убедиться, что все существующие тесты проходят перед Task 2.

### Task 2: Заполнять ячейки ГРП в `rn_vega_template.xlsx` и обновить интеграционные тесты

**Files:**
- Modify: `app/core/services/reports/owc_resp.py`
- Modify: `tests/mocks/reporters.py`
- Modify: `tests/mocks/holder.py`
- Modify: `tests/integration/test_reports.py`

- [x] В `app/core/services/reports/owc_resp.py` добавить константы в блок `_RN_VEGA_*` вверху модуля: `_RN_VEGA_FRAC_RESERVOIRS = "C21"` и `_RN_VEGA_LATEST_FRAC_DATE = "C22"`.
- [x] Добавить приватную функцию `_write_frac_info(ws: Worksheet, latest_frac_date: Any) -> None` (разместить в блоке приватных функций до `owc_resp_report`):
  - если `pd.isna(latest_frac_date)` — оставить `C21` и `C22` пустыми (`None`);
  - иначе — записать в `C21` пометку `н/д` через `_write_no_data(ws[_RN_VEGA_FRAC_RESERVOIRS])` (жирный красный, сигнал ручного заполнения списка пластов с ГРП), а в `C22` — `pd.Timestamp(latest_frac_date).date()`.
- [x] Вызвать `_write_frac_info(ws, props["latest_frac_date"].item())` внутри `_fill_rn_vega()`; не изменять `_fill_calculator()` и `_fill_analytics()`.
- [x] В `tests/mocks/reporters.py` расширить `OwcRespMock` параметром `empty_frac: bool = False` и колонкой `"latest_frac_date"` (непустая дата, например `pd.Timestamp(2024, 6, 15)`, по умолчанию и `None` при `empty_frac` или `empty_optional`); пробросить `empty_frac` через `HolderMock.owc_resp_reporter` в `tests/mocks/holder.py`.
- [x] Обновить `tests/integration/test_reports.py`:
  - в `test_owc_resp_report` для `WellTest.complex` проверить `interpretation["C21"].value == _NO_DATA`, жирный красный шрифт (`font.bold is True`, `font.color.rgb == _NO_DATA_COLOR`) и `interpretation["C22"].value.date() == date(2024, 6, 15)`;
  - добавить `test_owc_resp_report_without_frac` с `empty_frac=True`: проверить, что `interpretation["C21"].value is None` и `interpretation["C22"].value is None`, а остальные ячейки (включая `C16`) заполнены;
  - в `test_owc_resp_report_has_no_empty_cells` (с `empty_optional=True`) проверить, что `interpretation["C21"].value is None` и `interpretation["C22"].value is None`, и добавить `"C21"`, `"C22"` в множество допустимо пустых ячеек листа «Интерпретация» рядом с `"C9"`.
- [x] Выполнить реальный сквозной прогон `owc_resp_report` (`WellTest.complex`) на данных Oracle/OFM через контейнер `oraclelinux:8` для скважины с ГРП и скважины без ГРП, проверив значения и оформление ячеек `C16`, `C21`, `C22` в сгенерированном `rn_vega_template.xlsx`.
- [x] Запустить `uv run pytest tests/integration/test_reports.py -k owc_resp` и полный `uv run pytest`; все тесты должны пройти перед Task 3.

### Task 3: Verify acceptance criteria

**Files:**
- Verify: `app/infrastructure/db/models/ofm/udmurtneft_n.py`, `app/infrastructure/db/dao/sql/reporters/querysets/owc_resp/properties.py`, `app/core/services/reports/owc_resp.py`, `tests/mocks/reporters.py`, `tests/mocks/holder.py`, `tests/integration/test_reports.py`

- [x] Запустить полный набор тестов: `uv run pytest`.
- [x] Запустить линтер и проверку форматирования: `uv run ruff check app/ tests/` (если в WSL сработает артефакт прав 777 `EXE002`, дополнительно подтвердить чистый проход с `--ignore EXE002`) и `uv run ruff format --check app/ tests/`.
- [x] Запустить проверку типов: `uv run mypy app/`.
- [x] Проверить тестовое покрытие (`uv run coverage run -m pytest && uv run coverage report`) и убедиться в отсутствии регрессии покрытия по измененным модулям.

### Task 4: Update documentation

**Files:**
- Modify: `docs/app/reports/owc_resp.md`

- [x] Обновить `docs/app/reports/owc_resp.md` (включая дату `edited` в frontmatter):
  - в разделе «Стратегия выбора параметров» описать приоритет источников радиуса скважины (`WellFacility.inner_diameter / 2` при `facility_grp = 3730` с откатом на `WellHdrPty`, `property_id = 1071381`) и выбор даты последнего ГРП (`WellEvents`, `description IN ('GTT', 'GTM_DB')`, `dg_des(event_type) LIKE '%ГРП%'`, `reservoir_id`, `end_date <= on_date`);
  - в описании «RN Vega» и «Отсутствующие данные» зафиксировать поведение `C21` («Пласты с ГРП») и `C22` («Дата ГРП»): обе ячейки пустые при отсутствии ГРП, а при наличии ГРП в `C22` пишется дата, в `C21` — `н/д` жирным красным для ручного дозаполнения.
- [x] Не изменять `README.md` и `CLAUDE.md`/`AGENTS.md`, так как пользовательский интерфейс запуска и архитектура проекта не меняются.
