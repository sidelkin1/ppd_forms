# Формирование отчёта owc_resp одновременно с отчётом well_test

## Overview

При выгрузке отчёта `owc_resp` пользователь вместе с существующими файлами (`owc_resp_template.xlsx`, `analytics_template.xlsx`, а для вида исследования «Сложное» — `rn_vega_template.xlsx`) получает в том же ZIP-архиве заполненный шаблон `well_test_template.xlsx` с историей ГДИС, ГТМ и замерами на соседних скважинах.

Архитектурная стратегия (Вариант C — декомпозиция по потоку данных и композиция в entrypoint воркера):

- В `app/core/models/enums/well_test.py` зафиксировать единый источник правды для отображаемых названий (`WELL_TEST_NAMES`) и целей (`WELL_TEST_PURPOSES`) исследований с унифицированными латинскими буквами `H` (`U+0048`) и `P` (`U+0050`): `Hст`, `Pпл`, `Pпл + ФЕС пласта`, `ГДИС`. Использовать эти маппинги как в `to_well_test_result`, так и в `_fill_analytics` (устранив путаницу латинских `H`/`P` и кириллических `Н`/`Р` в `owc_resp`, тестах и документации).
- В DAO-слое разделить загрузку истории ГДИС из БД (`WellTestHistoryReporter`) и парсинг файла Сиам (`WellTestReporter`), чтобы формировать `well_test_template.xlsx` без загруженного файла.
- В сервисах `owc_resp` и `well_test` отделить подготовку данных, генерацию Excel-файлов и финальную упаковку ZIP, сохранив полную обратную совместимость `owc_resp_report` и `well_test_report`.
- Преобразование рассчитанной строки `props` в `WellTestResult` вынести в чистую функцию `to_well_test_result`.
- В точке входа воркера `create_owc_resp_report` переключиться на `ctx["ofm_local_dao"]()`, один раз загрузить и пересчитать данные `owc_resp`, затем параллельно в `asyncio.TaskGroup` сформировать файлы `owc_resp` и `well_test_template.xlsx` с политикой **fail-fast**, и один раз упаковать итоговый ZIP.
- Дефолтные параметры `gtm_period`, `gdis_period` и `radius` читать хелпером из `app/api/config/yaml/reports.yaml` (единый источник правды).
- В `reports.yaml` добавить для `owc_resp` необязательные таблицы `optional: [gdis, ns_ppd, ns_oil]` для индикации устаревания в UI.

## Context

- Files involved:
  - `app/core/models/enums/well_test.py` — добавить маппинги `WELL_TEST_NAMES` (`Hст`, `Pпл`, `ГДИС`) и `WELL_TEST_PURPOSES` (`Pпл`, `Pпл`, `Pпл + ФЕС пласта`) с латинскими `H` (`U+0048`) и `P` (`U+0050`).
  - `app/core/models/enums/__init__.py` — реэкспортировать `WELL_TEST_NAMES` и `WELL_TEST_PURPOSES`.
  - `app/infrastructure/db/dao/sql/reporters/querysets/owc_resp/properties.py` — добавить сокращённое назначение скважины `well_mode_sdes` (`dg_sdes(stock.c.prod_class)`).
  - `app/infrastructure/db/dao/complex/reporters/well_test.py` — выделить базовый `WellTestHistoryReporter` (без файлового парсера), унаследовать от него `WellTestReporter`.
  - `app/infrastructure/db/dao/complex/reporters/__init__.py` — экспортировать `WellTestHistoryReporter`.
  - `app/infrastructure/holder.py` — добавить свойство `well_test_history_reporter`.
  - `app/core/config/models/well_test.py` — новая Pydantic-модель `WellTestDefaults` (`gtm_period`, `gdis_period`, `radius`).
  - `app/core/config/models/__init__.py` — экспорт `WellTestDefaults` (если принят реэкспорт моделей).
  - `app/core/config/main.py` — кэшированный хелпер `get_well_test_defaults()`.
  - `app/api/config/yaml/reports.yaml` — добавить `tables: {optional: [gdis, ns_ppd, ns_oil]}` в секцию `owc_resp` (тексты опций `"Hст"` и `"Pпл"` уже используют латинские `H`/`P` — закрепить тестом).
  - `app/core/services/reports/well_test.py` — выделить публичную `generate_well_test_report(...)` (без `get_results()` и `make_archive`).
  - `app/core/services/reports/owc_resp.py` — перевести `_fill_analytics` на `WELL_TEST_NAMES` / `WELL_TEST_PURPOSES` (исправить кириллическую `Р` в `"Рпл"` и `"Рпл + ФЕС пласта"` на латинскую `P`), выделить `prepare_owc_resp_data(...)`, `generate_owc_resp_files(...)` и чистый маппер `to_well_test_result(...)`.
  - `app/core/services/reports/__init__.py` — экспортировать новые публичные функции сервисов.
  - `app/core/services/entrypoints/arq.py` — обновить `create_owc_resp_report`: `ctx["ofm_local_dao"]()`, параллельная генерация в `TaskGroup`, один `make_archive`.
  - `tests/mocks/reporters.py` — добавить колонку `well_mode_sdes` в `OwcRespMock`.
  - `tests/mocks/holder.py` — добавить мок `db_ofm_well_test_reporter` (возвращает `OfmWellTestMock`) для интеграционной проверки композиции.
  - `tests/unit/config/test_yaml_config.py` — тесты на `get_well_test_defaults()`, `tables.optional` у `owc_resp` и соответствие текстов `Hст`/`Pпл` в `reports.yaml` маппингу `WELL_TEST_NAMES`.
  - `tests/unit/reports/test_well_test.py` — тесты на `WellTestHistoryReporter` и `generate_well_test_report`.
  - `tests/unit/reports/test_owc_resp.py` — новый модуль unit-тестов на `WELL_TEST_NAMES`/`WELL_TEST_PURPOSES`, `to_well_test_result`, `prepare_owc_resp_data` и `generate_owc_resp_files`.
  - `tests/integration/test_reports.py` — обновить ожидаемые строки цели (`"Pпл"`, `"Pпл + ФЕС пласта"` с латинской `P`) в существующих `test_owc_resp_report` / `test_owc_resp_report_without_rates`, а также добавить интеграционные тесты сквозного `create_owc_resp_report` (состав ZIP, заполнение `well_test_template.xlsx`, пустая инклинометрия, fail-fast).
  - `docs/app/reports/owc_resp.md` — обновить состав выходных файлов, примечание о локальных таблицах и исправить кириллическую `Р` в `Рпл + ФЕС пласта` на латинскую `P` (`Pпл + ФЕС пласта`).

- Related patterns:
  - Чтение YAML-конфига в кэшированный Pydantic-объект уже реализовано в `app/core/config/main.py` (`get_mmb_settings()`) и `app/common/parsers.py` (`read_config_map()`).
  - Все запросы `well_test` (`LocalWellTestReporter`, `ofm_neighbs`, `pvt_props`, `perfs`) работают по короткому имени объекта без суффикса `"(Руд)"` — см. `app/infrastructure/db/dao/sql/reporters/querysets/well_test/common.py`.
  - Ствол `props["branch"]` в `owc_resp` уже определён на `on_date` по тому же правилу открытых перфораций, что и в `well_test/branches.py` — повторный запрос `branches` в OFM не требуется.
  - `_process_drawings` в `app/core/services/reports/well_test.py` корректно обрабатывает `isobars=None`.
  - `test_report_yaml_table_paths_valid` и `app/static/javascript/reports/staleness.js` уже поддерживают секцию `tables` только с `optional` без `required`.
  - Внешние заголовки и данные других отчётов (например, парсинг столбца `"Рпл"` из Excel-сводной в `app/infrastructure/files/dao/reporters/isobar.py` и исходные CSV в `data/well_test.csv`) **не изменять** — унификация `Hст` / `Pпл` касается именно `WellTest`, `owc_resp`, его тестов и документации.
  - Модели OFM используют `Reflected`; unit-тесты компиляции SQLAlchemy-запросов с подменой столбцов OFM не добавлять.

- Маппинг `props` (`owc_resp`) → `WellTestResult` (`well_test`):

  | Поле `WellTestResult` | Источник | Примечания |
  |---|---|---|
  | `field` | `props["field"].item()` | Совпадает с `field.name` (`DictG.description`) |
  | `reservoir` | `reservoir.name.replace("(Руд)", "")` | Короткое имя (`dg_sdes`) без суффикса `"(Руд)"` для совпадения с локальной БД и OFM `well_test` |
  | `report_reservoir` | `props["reservoir"].item()` | Полное описание объекта (`dg_des`) для ячейки `E5` листа `отчет` |
  | `well` | `props["well"].item()` | Базовый номер скважины без суффикса ствола |
  | `branch` | `props["branch"].item()` | Уже вычисленный ствол на `on_date` |
  | `well_type` | `props["well_mode_sdes"].item()` | Новая колонка `dg_sdes(stock.c.prod_class)` (напр. `НЕФ`/`НАГ`) |
  | `well_test` | `WELL_TEST_NAMES[well_test]` | Общий маппинг из `app/core/models/enums/well_test.py`: `"Hст"` (`static_level`, лат. `H`), `"Pпл"` (`pressure`, лат. `P`), `"ГДИС"` (`complex`) |
  | `end_date` | `on_date` (`datetime.date`) | Передавать напрямую Python `date`, а не `pd.Timestamp` |
  | `resp_owc` | `None` если `pd.isna(val)` иначе `float(val)` | При пустой инклинометрии `_calc_pressures` даёт `np.nan` — обязательно переводить в `None` |
  | `permeability`, `skin_factor`, `prod_index`, `frac_length`, `reliability`, `isobars` | `None` | В `owc_resp` отсутствуют |
  | `purpose` | `WELL_TEST_PURPOSES[well_test]` | Общий маппинг из `app/core/models/enums/well_test.py`: `"Pпл"` (`static_level`/`pressure`, лат. `P`), `"Pпл + ФЕС пласта"` (`complex`, лат. `P`) |

- Dependencies: новых внешних зависимостей нет; используются существующие `asyncio.TaskGroup`, `pydantic`, `pandas`, `openpyxl`, `shutil.make_archive`.

## Development Approach

- **Testing approach**: Regular — реализация шага, затем новые и обновлённые тесты.
- Выполнять задачи последовательно и полностью завершать каждую перед переходом к следующей.
- **CRITICAL: every task MUST include new/updated tests** — каждая задача с изменением кода включает тесты.
- **CRITICAL: all tests must pass before starting next task** — после каждой задачи запускать полный `uv run pytest`.
- Соблюдать порядок объявлений в модуле из `AGENTS.md`: импорты → константы (публичные перед приватными) → исключения → приватные функции/методы → публичные функции/методы; `line-length=79`, `max-complexity=10`.
- Не менять существующие бинарные шаблоны `data/*.xlsx`.
- Политика ошибок — **fail-fast**: любая ошибка при чтении локальной БД, OFM или генерации `well_test_template.xlsx` отменяет параллельную задачу в `TaskGroup` и пробрасывается наружу без создания неполного ZIP-архива.

## Implementation Steps

### Task 1: Подготовить маппинги `WellTest`, DAO, конфиг дефолтных параметров и `reports.yaml`

**Files:**
- Modify: `app/core/models/enums/well_test.py`
- Modify: `app/core/models/enums/__init__.py`
- Modify: `app/infrastructure/db/dao/sql/reporters/querysets/owc_resp/properties.py`
- Modify: `app/infrastructure/db/dao/complex/reporters/well_test.py`
- Modify: `app/infrastructure/db/dao/complex/reporters/__init__.py`
- Modify: `app/infrastructure/holder.py`
- Create: `app/core/config/models/well_test.py`
- Modify: `app/core/config/models/__init__.py`
- Modify: `app/core/config/main.py`
- Modify: `app/api/config/yaml/reports.yaml`
- Modify: `tests/mocks/reporters.py`
- Modify: `tests/unit/config/test_yaml_config.py`
- Modify: `tests/unit/reports/test_well_test.py`

- [x] В `app/core/models/enums/well_test.py` добавить публичные словари (единый источник правды с латинскими `H` `U+0048` и `P` `U+0050`):
  ```python
  WELL_TEST_NAMES: dict[WellTest, str] = {
      WellTest.static_level: "Hст",
      WellTest.pressure: "Pпл",
      WellTest.complex: "ГДИС",
  }

  WELL_TEST_PURPOSES: dict[WellTest, str] = {
      WellTest.static_level: "Pпл",
      WellTest.pressure: "Pпл",
      WellTest.complex: "Pпл + ФЕС пласта",
  }
  ```
  Реэкспортировать `WELL_TEST_NAMES` и `WELL_TEST_PURPOSES` в `app/core/models/enums/__init__.py`.
- [x] В `app/infrastructure/db/dao/sql/reporters/querysets/owc_resp/properties.py` добавить в `select_properties()` колонку `func.udmurtneft_n.dg_sdes(stock.c.prod_class).label("well_mode_sdes")` рядом с `well_mode`.
- [x] В `tests/mocks/reporters.py` добавить `"well_mode_sdes": ["НЕФ"]` в `OwcRespMock.read_all`, чтобы мок соответствовал обновлённой схеме `props`.
- [x] В `app/infrastructure/db/dao/complex/reporters/well_test.py` выделить `@dataclass class WellTestHistoryReporter` с полями `history: db.LocalWellTestReporter` и `ofm: db.OfmWellTestReporter`, перенести в него `get_well_gtms`, `get_well_tests`, `get_neighbs`, `get_neighb_tests`, `get_pvt`, `get_perfs` и `read_all`.
- [x] Унаследовать `WellTestReporter(WellTestHistoryReporter)`, добавив поле `results: files.WellTestReporter` и оставив `_get_branch` и `get_results`. Проверить совместимость порядка аргументов конструктора `WellTestReporter` в `HolderDAO` и в существующих тестах (использовать явный порядок полей или keyword-аргументы, не ломая существующие вызовы).
- [x] Экспортировать `WellTestHistoryReporter` в `app/infrastructure/db/dao/complex/reporters/__init__.py` и добавить свойство `well_test_history_reporter` в `app/infrastructure/holder.py`, использующее только `self.db_local_well_test_reporter` и `self.db_ofm_well_test_reporter` (без `path` и `delimiter`).
- [x] Создать `app/core/config/models/well_test.py` с Pydantic-моделью `WellTestDefaults` (`gtm_period: PositiveInt`, `gdis_period: PositiveInt`, `radius: NonNegativeFloat`), реэкспортировать в `app/core/config/models/__init__.py`.
- [x] В `app/core/config/main.py` добавить `@lru_cache def get_well_test_defaults() -> WellTestDefaults`, читающий секцию `"well_test"` из `get_paths().report_config` через `read_config_map(..., "path")` и извлекающий `value` для `gtm_period`, `gdis_period`, `radius`.
- [x] В `app/api/config/yaml/reports.yaml` добавить в элемент `owc_resp`:
  ```yaml
  tables:
    optional:
    - gdis
    - ns_ppd
    - ns_oil
  ```
- [x] В `tests/unit/config/test_yaml_config.py` добавить тесты:
  - проверка `get_well_test_defaults()` на соответствие значениям `gtm_period`, `gdis_period`, `radius` в `reports.yaml` (`50`, `50`, `500`);
  - проверка, что у `owc_resp` в `reports.yaml` заданы `tables.optional == ["gdis", "ns_ppd", "ns_oil"]` и нет `required`;
  - проверка, что тексты опций `static_level` и `pressure` в `reports.yaml` совпадают с `WELL_TEST_NAMES` (латинские `H` и `P`), а также полнота ключей `WELL_TEST_NAMES` и `WELL_TEST_PURPOSES` для всех элементов `WellTest`.
- [x] В `tests/unit/reports/test_well_test.py` добавить тест на работу `WellTestHistoryReporter.read_all(...)` без `FileWellTestReporter` и проверить создание `holder.well_test_history_reporter` без `path`/`delimiter` в `kwargs`.
- [x] Запустить `uv run pytest tests/unit/config/test_yaml_config.py tests/unit/reports/test_well_test.py`, затем полный `uv run pytest`.

### Task 2: Разделить генерацию и архивацию в сервисах `well_test` и `owc_resp`, унифицировать `Hст`/`Pпл` и реализовать `to_well_test_result`

**Files:**
- Modify: `app/core/services/reports/well_test.py`
- Modify: `app/core/services/reports/owc_resp.py`
- Modify: `app/core/services/reports/__init__.py`
- Create: `tests/unit/reports/test_owc_resp.py`
- Modify: `tests/unit/reports/test_well_test.py`
- Modify: `tests/integration/test_reports.py`

- [x] В `app/core/services/reports/well_test.py` выделить публичную асинхронную функцию:
  ```python
  async def generate_well_test_report(
      path: Path,
      template: Path,
      arrow: Path,
      results: list[WellTestResult],
      gtm_period: int,
      gdis_period: int,
      radius: float,
      dao: WellTestHistoryReporter,
      pool: ProcessPoolManager,
  ) -> None:
  ```
  которая вызывает `dao.read_all(...)` и `pool.run(_process_data, results, dfs, path, template, arrow)` **без** вызова `make_archive`.
- [x] Обновить `well_test_report(...)` так, чтобы она вызывала `results = await dao.get_results()`, затем `await generate_well_test_report(...)` и `make_archive(str(path), "zip", root_dir=path)`, полностью сохранив текущую сигнатуру и поведение.
- [x] В `app/core/services/reports/owc_resp.py` в `_fill_analytics` перевести заполнение цели и вида исследования на общий источник правды из `app/core/models/enums/well_test.py`:
  - `ws[_ANALYTICS_WELL_TEST_GOAL].value = WELL_TEST_PURPOSES[well_test]` (исправляет кириллическую `Р` в `"Рпл"` и `"Рпл + ФЕС пласта"` на латинскую `P`: `"Pпл"` и `"Pпл + ФЕС пласта"`);
  - для `WellTest.static_level` и `WellTest.pressure`: `ws[_ANALYTICS_WELL_TEST_ACTUAL].value = WELL_TEST_NAMES[well_test]` (`"Hст"` / `"Pпл"`), а `_ANALYTICS_WELL_TEST_PLAN` — `"Pпл по Hст"` / `"Pпл"` (латинские `P`/`H`); для `WellTest.complex` по-прежнему не заполнять `_ANALYTICS_WELL_TEST_ACTUAL` и `_ANALYTICS_WELL_TEST_PLAN`.
- [x] В `app/core/services/reports/owc_resp.py` выделить публичные функции (соблюдая порядок модуля: константы → приватные → публичные):
  - `prepare_owc_resp_data(field, reservoir, well, pressure, depth, on_date, dao, pool) -> dict[str, pd.DataFrame]` — вызывает `dao.read_all`, `_check_props`, `pool.run(_calc_pressures, ...)` и возвращает `dfs`.
  - `generate_owc_resp_files(dfs, path, calculator_template, analytics_template, rn_vega_template, well_test, pool) -> None` — параллельно в `TaskGroup` формирует `owc_resp_template.xlsx`, `analytics_template.xlsx` и (при `WellTest.complex`) `rn_vega_template.xlsx`, без `make_archive`.
  - `to_well_test_result(props: pd.DataFrame, reservoir: UneftReservoirDB, well_test: WellTest, on_date: date) -> WellTestResult` — чистая функция-маппер по таблице из раздела Context (использует `WELL_TEST_NAMES[well_test]`, `WELL_TEST_PURPOSES[well_test]`, `reservoir.name.replace("(Руд)", "")`, `NaN → None` для `resp_owc`, Python `date` для `end_date`, `None` для отсутствующих полей).
- [x] Обновить `owc_resp_report(...)` так, чтобы она вызывала `prepare_owc_resp_data` → `generate_owc_resp_files` → `make_archive`, полностью сохранив существующую сигнатуру.
- [x] Обновить ожидаемые строки цели в `tests/integration/test_reports.py` (`test_owc_resp_report` и `test_owc_resp_report_without_rates`) с кириллической `"Рпл"` / `"Рпл + ФЕС пласта"` на латинскую `"Pпл"` / `"Pпл + ФЕС пласта"`.
- [x] Экспортировать `prepare_owc_resp_data`, `generate_owc_resp_files`, `to_well_test_result` и `generate_well_test_report` в `app/core/services/reports/__init__.py`.
- [x] Создать `tests/unit/reports/test_owc_resp.py` с unit-тестами:
  - маппинг `to_well_test_result` для всех трёх значений `WellTest` (`static_level`, `pressure`, `complex`): проверка `field`, `reservoir` (в т.ч. снятие суффикса `"(Руд)"`), `report_reservoir`, `well`, `branch`, `well_type` (`well_mode_sdes`), `well_test` (`"Hст"`, `"Pпл"`, `"ГДИС"` с явной проверкой латинских `H`/`P`), `end_date` (тип `date`, не `Timestamp`), `resp_owc`, `purpose` (`"Pпл"`, `"Pпл + ФЕС пласта"` с латинской `P`), а также `None` для всех пустых полей и `isobars`;
  - преобразование `owc_pressure = float("nan")` → `resp_owc is None` при пустой инклинометрии;
  - проверка совместимости `WellTestResult`, полученного из `to_well_test_result`, с `_process_data` на реальном шаблоне `data/well_test_template.xlsx` (в т.ч. при пустой истории и при `resp_owc=None`).
- [x] В `tests/unit/reports/test_well_test.py` добавить тест `generate_well_test_report`, подтверждающий создание `well_test_template.xlsx` в `path` без создания `.zip`.
- [x] Запустить `uv run pytest tests/unit/reports/test_owc_resp.py tests/unit/reports/test_well_test.py tests/integration/test_reports.py -k owc_resp`, затем полный `uv run pytest`.

### Task 3: Скомпоновать параллельное формирование отчётов в `create_owc_resp_report`

**Files:**
- Modify: `app/core/services/entrypoints/arq.py`
- Modify: `tests/mocks/holder.py`
- Modify: `tests/integration/test_reports.py`

- [x] В `app/core/services/entrypoints/arq.py` обновить `create_owc_resp_report`:
  - перевести контекст БД с `ctx["ofm_dao"]()` на `ctx["ofm_local_dao"]()`;
  - получить дефолтные параметры через `defaults = get_well_test_defaults()`;
  - вызвать `dfs = await prepare_owc_resp_data(...)` и `result = to_well_test_result(dfs["props"], response.task.reservoir, response.task.well_test, response.task.on_date)`;
  - запустить в `async with asyncio.TaskGroup() as tg:` параллельно `generate_owc_resp_files(...)` и `generate_well_test_report(..., results=[result], gtm_period=defaults.gtm_period, gdis_period=defaults.gdis_period, radius=defaults.radius, dao=holder.well_test_history_reporter, pool=ctx["pool"])`;
  - после выхода из контекста БД (`async with ctx["ofm_local_dao"]()`) выполнить один `make_archive(str(path), "zip", root_dir=path)`.
- [x] Проверить, что при исключении в любой из задач `TaskGroup` (например, ошибка БД или генерации `well_test_template.xlsx`) исключение не подавляется и `<path>.zip` не создаётся (fail-fast).
- [x] В `tests/mocks/holder.py` добавить свойство `db_ofm_well_test_reporter`, возвращающее `OfmWellTestMock(self.kwargs["ofm_pool"])`, чтобы `HolderMock.well_test_history_reporter` работал в интеграционных тестах поверх реального `local_pool` (PostgreSQL) и мока OFM.
- [x] В `tests/integration/test_reports.py` добавить интеграционные тесты для `create_owc_resp_report`:
  - сквозной прогон для `static_level`, `pressure`, `complex` (и кейса с пустой инклинометрией):
    - проверить содержимое итогового ZIP-архива: для `static_level`/`pressure` — `owc_resp_template.xlsx`, `analytics_template.xlsx`, `well_test_template.xlsx`; для `complex` — дополнительно `rn_vega_template.xlsx`;
    - проверить в `well_test_template.xlsx` заголовок `отчет!B3` (с `"Hст"` / `"Pпл"` / `"ГДИС"`), дату `E4`, объект `E5`, цель `E6` (`"Pпл"` / `"Pпл + ФЕС пласта"` с латинской `P`), строку текущего замера (включая `resp_owc` или `None` при пустой инклинометрии) и данные на `Лист1` (в т.ч. историю из локальной PostgreSQL);
    - проверить, что `OwcRespReporter.read_all` вызывается ровно один раз;
  - fail-fast тест: при ошибке в `well_test_history_reporter.read_all` задача `create_owc_resp_report` падает с исключением и ZIP-архив не создаётся.
- [x] Запустить `uv run pytest tests/integration/test_reports.py -k owc_resp`, затем полный `uv run pytest`.

### Task 4: Verify acceptance criteria

**Files:**
- Verify: все изменённые и созданные файлы из Task 1–3.

- [x] Запустить полный набор тестов: `uv run pytest` (все unit- и integration-тесты зелёные). — 240 passed, 1 skipped.
- [x] Запустить линтер и проверку форматирования: `uv run ruff check app/ tests/` и `uv run ruff format --check app/ tests/`. — только до-существующие экологические EXE002 (права 755 на WSL-монтировании, помечаются по всему репозиторию включая нетронутые файлы); формат — 482 файла чисты.
- [x] Запустить проверку типов: `uv run mypy app/`. — no issues in 435 source files.
- [x] Проверить отсутствие смешения кириллических `Н`/`Р` и латинских `H`/`P` в обозначениях `Hст`/`Pпл` в `app/core/models/enums/well_test.py`, `app/core/services/reports/owc_resp.py`, `app/api/config/yaml/reports.yaml`, `tests/` (в области `owc_resp`) и `docs/app/reports/owc_resp.md`. — код, секция `owc_resp` в `reports.yaml` и тесты чисты (латинские `H`/`P`); оставшиеся кириллические `Рпл` в `docs/app/reports/owc_resp.md` — до-существующие, их исправление запланировано в Task 5; вхождения в секциях `mmb`/`isobar` и `isobar`-тестах вне области (внешние заголовки не изменяются).
- [x] Проверить соблюдение правил из `AGENTS.md`: порядок секций в изменённых модулях (константы наверху, приватные перед публичными), отсутствие циклических и приватных импортов между `owc_resp.py` и `well_test.py`. — соблюдён; единственное отклонение (`_load_replace` внизу `arq.py`) — до-существующий код, не затронутый веткой; `owc_resp.py` и `well_test.py` не импортируют друг друга.

### Task 5: Update documentation

**Files:**
- Modify: `docs/app/reports/owc_resp.md`
- Modify: docstrings в изменённых модулях (`enums/well_test.py`, `owc_resp.py`, `well_test.py`, `complex/reporters/well_test.py`, `config/main.py`).

- [x] В `docs/app/reports/owc_resp.md`:
  - унифицировать обозначения `Hст` и `Pпл` (исправить кириллическую `Р` в `Рпл + ФЕС пласта` на латинскую `P` → `Pпл + ФЕС пласта`);
  - добавить в раздел «Формат выходных файлов» описание `well_test_template.xlsx` (формируется для всех видов исследования с дефолтными параметрами периода ГТМ, ГДИС и радиуса из `reports.yaml`);
  - обновить описание состава ZIP-архива для `Hст`/`Pпл` (3 файла) и `Сложное` (4 файла);
  - добавить примечание (admonition), что для заполнения истории ГДИС/ГТМ и соседей в `well_test_template.xlsx` используются локальные таблицы **Аналитика ГДИС**, **НС ППД**, **НС НФ** (необязательные, при отсутствии истории выгружается только текущий замер).
- [x] Проверить актуальность docstrings новых публичных функций и классов.
- [x] Не изменять `CLAUDE.md` / `AGENTS.md`, так как базовые слои и паттерны проекта не меняются.
- [x] Повторно прогнать `uv run pytest` и `uv run ruff check app/ tests/` после правки документации/docstrings. — 240 passed, 1 skipped; ruff — только до-существующие экологические EXE002, формат чист.

## Post-Completion

Ручные проверки на реальной OFM/Oracle (с подключением из `.env`):

- [ ] Выполнить `OwcRespReporter.read_all` на реальной OFM и убедиться, что новая колонка `well_mode_sdes` возвращается корректно (`НЕФ`/`НАГ` и т.п.) без ошибок Oracle.
- [ ] Сформировать отчёт `owc_resp` через веб-интерфейс для всех трёх видов исследования (`Hст`, `Pпл`, `Сложное`), открыть итоговый ZIP и визуально проверить `well_test_template.xlsx` и `analytics_template.xlsx` в Excel (заголовок `B3`, объект `E5`, цель `E6` с латинскими `H`/`P`, история на текущем стволе, ГТМ, график `Pпл`, соседние ГДИС на `Лист1`, отсутствие ошибок формул и диаграмм).
- [ ] Проверить сценарий со скважиной, у которой объект в OFM имеет суффикс `"(Руд)"` — убедиться, что история ГДИС, перфорации, PVT и соседи находятся корректно.
- [ ] Проверить в веб-интерфейсе на карточке отчёта `owc_resp` отображение индикатора устаревания необязательных локальных таблиц (`Аналитика ГДИС`, `НС ППД`, `НС НФ`).
