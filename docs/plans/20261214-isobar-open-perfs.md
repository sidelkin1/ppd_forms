# ГИС-привязка открытых перфораций, уточнение НЛД и агрегаты столбца R в отчёте «Изобары»

## Overview

Доработать отчёт «Сводная таблица для карт изобар» (`isobar`) в четырёх связанных направлениях:

1. **ГИС-привязка открытых перфораций (`open_perfs.py`)**: определять истинный объект разработки открытого интервала перфорации через пересечение с результатами интерпретации ГИС `well_log_result_sublayers` (`interpreter IN (1, 3)`), сохраняя fallback на `WellPerforations.layer_id`, если по ГИС объект (`reservoir`) не найден.
2. **Исправление поиска последующих событий НЛД (`nld_perfs.py`)**: искать последующие перфорации не по точному равенству `(top, base)`, а по полному вхождению исходного НЛД-интервала (`wp2.top <= wp.top AND wp2.base >= wp.base AND wp2.comp_date >= wp.close_date`), определяя последнее событие, как и ранее, с наибольшими `close_date`, `comp_date` и `rec_id` — той же сортировкой, что `KEEP (DENSE_RANK LAST ORDER BY CLOSE_DATE, COMP_DATE, REC_ID)` в контрольном SQL.
3. **Признак открытой перфорации в выгрузке фонда (`stock.py`)**: добавить в выборку фонда флаг `has_open_perf` — наличие для тройки `(uwi, reservoir_id, bs_uwi)` записи в `opened` (`select_open_wellbores`).
4. **Агрегаты в столбце `R` итоговой книги (`columns.py`, `preparation.py`, `workbook.py`)**:
   - для строк текущего фонда (`status` не входит в `IsobarStatus`): `[нет ИП]` (зелёный курсив, если `has_open_perf` ложен), `[НЛД - <объекты>]` (красный курсив, по НЛД-строкам того же ствола `(field, well_name)` на других объектах) и `[открыт. перф. - <объекты>]` (синий курсив, по строкам `открыт. перф.` того же ствола `(field, well_name)` на других объектах); несколько агрегатов сцепляются через ` + ` с сохранением индивидуального цвета каждого фрагмента через `CellRichText`;
   - для строк `[стар. ствол]`: `[нет текущ. ствола]` (серый курсив), если у той же родительской скважины на данном объекте `(field, parent, cid)` не осталось ни одного ствола текущего фонда.

Публичный интерфейс отчёта, параметры `select_stock` и логика `select_well_perfs` (`perfs.py`) не меняются.

## Context

- Files involved:
  - `app/infrastructure/db/dao/sql/reporters/querysets/isobar/open_perfs.py` — привязка открытых перфораций к `WellLogResultSublayers` с fallback на `layer_id`.
  - `app/infrastructure/db/dao/sql/reporters/querysets/isobar/nld_perfs.py` — self-join `WellPerforations` по полному вхождению НЛД-интервала и выбор последнего события по `(close_date, comp_date, rec_id)`.
  - `app/infrastructure/db/dao/sql/reporters/querysets/isobar/stock.py` — вычисление и проброс флага `has_open_perf` в итоговую выборку фонда.
  - `app/core/services/reports/isobar/columns.py` — номер колонки `COL_AGGREGATES = 18` (`R`), подписи и цвета агрегатов.
  - `app/core/services/reports/isobar/preparation.py` — расчёт агрегатов строки (кортеж пар `(text, argb_color)`) в `prepare_dataframe()`.
  - `app/core/services/reports/isobar/workbook.py` — запись и оформление столбца `R` (одиночный текст или `CellRichText` с `TextBlock`/`InlineFont`).
  - `tests/unit/reports/test_isobar_aggregates.py` — новые unit-тесты расчёта агрегатов.
  - `tests/unit/reports/test_isobar_workbook.py` — новые unit-тесты рендера одиночных и составных агрегатов в Excel.
  - `tests/mocks/reporters.py` — добавление `has_open_perf` и контрольных строк для всех вариантов агрегатов в `OfmIsobarMock`.
  - `tests/integration/test_reports.py` — обновление `test_isobar_report` и ручного `stock`-фрейма под `has_open_perf` и столбец `R`.
  - `docs/app/reports/isobar.md` — обновление технического описания отчёта в стиле ASD-STE100 на русском языке.
- Related patterns:
  - `WellLogResultSublayers` уже объявлен в `app/infrastructure/db/models/ofm/udmurtneft_n.py` (отражённая модель OFM) и используется с фильтром `interpreter.in_((1, 3))` в `app/infrastructure/db/dao/sql/ofm/querysets/well_profile.py`.
  - В `stock.py` подзапросы `fund`, `nld`, `opened` уже объединены через `union_all` и ранжируются по `key = (uwi, reservoir_id, bs_uwi)`; оконный `func.max(case((combined.c.source == _OPEN_PERF, 1), else_=0)).over(partition_by=key)` даёт `has_open_perf` без повторного выполнения `select_open_wellbores()`.
  - `IsobarStatus` (`app/core/models/enums/isobar.py`) задаёт доменный перечень синтетических статусов (`old_wellbore`, `nld`, `open_perf`); его значения используются для отличия строк текущего фонда от синтетических строк, а `SYNTHETIC_STATUS_COLORS` в `columns.py` хранит ARGB-цвета статусов (`стар. ствол` — `FF808080`, `НЛД` — `FFFF0000`, `открыт. перф.` — `FF2E75B6`).
  - `workbook.py` уже открывает шаблон с `rich_text=True` и использует `openpyxl` 3.1.5 (`CellRichText`, `TextBlock`, `InlineFont`).
  - По решению пользователя поиск НЛД и открытых перфораций на других объектах для строки текущего фонда выполняется строго по тому же стволу `(field, well_name)`, а проверка `[нет текущ. ствола]` для `стар. ствол` — по родительской скважине и объекту `(field, parent, cid)`.
- Dependencies: новых внешних зависимостей нет; для проверки SQL на реальной OFM/Oracle в thick-режиме используется Docker-образ на базе `worker.Dockerfile` (с Oracle Instant Client) и параметры подключения из `.env`.

## Development Approach

- **Testing approach**: Regular (сначала код, затем unit- и интеграционные тесты).
- Выполнять задачи последовательно, полностью завершая каждую перед переходом к следующей.
- **CRITICAL: every task MUST include new/updated tests** — каждая задача с изменением кода включает новые или обновлённые тесты.
- **CRITICAL: all tests must pass before starting next task** — после каждой задачи с кодом запускать полный `uv run pytest`.
- Не создавать unit-тесты компиляции SQLAlchemy-запросов и не моделировать отражённые столбцы OFM в тестах.
- Работоспособность SQL, ГИС-привязку, fallback на `layer_id`, логику вхождения НЛД-интервалов и `has_open_perf` проверять на реальной OFM/Oracle из контейнера на базе `worker.Dockerfile` (thick-режим); моки используются только для проверки обработки данных и формирования Excel.
- Не менять существующий бинарный шаблон: оформление столбца `R` применяется при генерации отчёта.
- Соблюдать порядок модулей из `AGENTS.md`: импорты → константы (публичные перед приватными) → исключения → приватные функции → публичные функции.

## Implementation Steps

### Task 1: Обновить выборки OFM (`open_perfs.py`, `nld_perfs.py`, `stock.py`)

**Files:**
- Modify: `app/infrastructure/db/dao/sql/reporters/querysets/isobar/open_perfs.py`
- Modify: `app/infrastructure/db/dao/sql/reporters/querysets/isobar/nld_perfs.py`
- Modify: `app/infrastructure/db/dao/sql/reporters/querysets/isobar/stock.py`
- Modify: `tests/mocks/reporters.py`
- Modify: `tests/integration/test_reports.py`

- [x] В `open_perfs.py` добавить `outerjoin` с `WellLogResultSublayers` по условиям `uwi == WellPerforations.uwi`, `interpreter.in_((1, 3))`, `top <= WellPerforations.base`, `WellPerforations.top <= base` и `WellLogResultSublayers.reservoir.is_not(None)` (фильтр `is_not(None)` в `ON` гарантирует, что fallback на `layer_id` срабатывает только когда ни один пересекающийся пропласток ГИС не дал непустой `reservoir`, и не порождает лишнюю строку по `layer_id` рядом с найденным объектом ГИС).
- [x] В `open_perfs.py` ввести `resolved_reservoir = func.coalesce(WellLogResultSublayers.reservoir, WellPerforations.layer_id)`, перевести соединение с `DictG` на `DictG.id == resolved_reservoir` и возвращать `resolved_reservoir.label("raw_reservoir_id")` и `base_reservoir_id().label("reservoir_id")`; сохранить фильтр по `on_date`, исключение `NLD_COMP_TYPES` и `.distinct()`. Не изменять `perfs.py`.
- [x] В `nld_perfs.py` заменить `_select_nld_events()` и точное разбиение по `(uwi, layer_id, top, base)` в `_select_open_nld_intervals()` на self-join `wp` (`comp_type.in_(NLD_COMP_TYPES)` и `close_date - comp_date == 1`) с `outerjoin` `wp2` по условию `wp2.rec_id == wp.rec_id OR (wp2.uwi == wp.uwi AND wp2.layer_id == wp.layer_id AND wp2.top <= wp.top AND wp2.base >= wp.base AND wp2.comp_date >= wp.close_date)`.
- [x] В `_select_open_nld_intervals()` ранжировать строки по `row_number().over(partition_by=(wp.uwi, wp.layer_id, wp.top, wp.base), order_by=(wp2.close_date.desc(), wp2.comp_date.desc(), wp2.rec_id.desc()))` и отбирать `rn == 1` с `comp_type.in_(NLD_COMP_TYPES)` — эквивалентно контрольному `GROUP BY ... HAVING MAX(WP2.COMP_TYPE) KEEP (DENSE_RANK LAST ORDER BY WP2.CLOSE_DATE, WP2.COMP_DATE, WP2.REC_ID) IN nld`. Сохранить контракт `select_nld_wellbores()`.
- [x] В `stock.py` внутри `_select_wellbores()` в `ranked` добавить оконное выражение `func.max(case((combined.c.source == _OPEN_PERF, 1), else_=0)).over(partition_by=key).label("has_open_perf")` и пробросить `has_open_perf` через `_select_wellbores()`, `_select_stock()` и `_STOCK_COLUMNS` в `select_stock()`.
- [x] Обновить docstring и комментарии в `open_perfs.py`, `nld_perfs.py` и `stock.py`.
- [x] Добавить колонку `has_open_perf` в `OfmIsobarMock` (`tests/mocks/reporters.py`) и в ручной `stock`-фрейм в `tests/integration/test_reports.py` (около строки 1095); не добавлять unit-тесты компиляции SQLAlchemy или моки отражённых столбцов OFM.
- [x] Запустить `uv run pytest` — все тесты должны пройти перед Task 2.

### Task 2: Реализовать расчёт агрегатов столбца R в подготовке данных

**Files:**
- Modify: `app/core/services/reports/isobar/columns.py`
- Modify: `app/core/services/reports/isobar/preparation.py`
- Create: `tests/unit/reports/test_isobar_aggregates.py`

- [x] В `columns.py` добавить `COL_AGGREGATES = 18  # R` и константы агрегатов: `AGGREGATE_NO_PERF = "нет ИП"`, `AGGREGATE_NO_CURRENT = "нет текущ. ствола"`, `AGGREGATE_SEPARATOR = " + "`, `AGGREGATE_NO_PERF_COLOR = "FF008000"` (зелёный). Для `НЛД`, `открыт. перф.` и `нет текущ. ствола` переиспользовать цвета из `SYNTHETIC_STATUS_COLORS` (`FFFF0000`, `FF2E75B6`, `FF808080`).
- [x] В `preparation.py` объявить константу `_SYNTHETIC_STATUSES = frozenset(status.value for status in IsobarStatus)` в блоке констант наверху модуля и реализовать приватную функцию `_fill_aggregates(df: pd.DataFrame) -> pd.DataFrame` (в блоке приватных функций перед публичными), добавляющую колонку `aggregates` — кортеж пар `(text, argb_color)` для каждой строки (пустой кортеж `()`, если агрегатов нет):
  - для строк текущего фонда (`~df["status"].isin(_SYNTHETIC_STATUSES)`):
    1. если `not bool(has_open_perf)` (пустые/0/False считаются отсутствием ИП) — добавить `("[нет ИП]", AGGREGATE_NO_PERF_COLOR)`;
    2. собрать уникальные `cid` других объектов (`other_cid != row_cid`) того же ствола `(field, well_name)` со статусом `IsobarStatus.nld.value`, отсортировать через `_natural_key` и при наличии добавить `(f"[НЛД - {', '.join(cids)}]", SYNTHETIC_STATUS_COLORS[IsobarStatus.nld.value])`;
    3. собрать уникальные `cid` других объектов (`other_cid != row_cid`) того же ствола `(field, well_name)` со статусом `IsobarStatus.open_perf.value`, отсортировать через `_natural_key` и при наличии добавить `(f"[открыт. перф. - {', '.join(cids)}]", SYNTHETIC_STATUS_COLORS[IsobarStatus.open_perf.value])`;
  - для строк `IsobarStatus.old_wellbore.value` (`стар. ствол`): проверить, есть ли хотя бы одна строка текущего фонда с тем же `(field, parent, cid)`; если нет — добавить `("[нет текущ. ствола]", SYNTHETIC_STATUS_COLORS[IsobarStatus.old_wellbore.value])`;
  - для строк `НЛД` и `открыт. перф.` оставлять `()`.
- [x] Вызвать `_fill_aggregates(df)` в `prepare_dataframe()` (после склейки и до/после сортировки — результат не зависит от порядка строк благодаря сортировке `cid` через `_natural_key`).
- [x] Написать unit-тесты в `tests/unit/reports/test_isobar_aggregates.py`, покрывающие:
  - текущий фонд с `has_open_perf=1` без перфораций на других объектах (`()`);
  - текущий фонд с `has_open_perf=0` (`[нет ИП]`);
  - текущий фонд с НЛД на нескольких других объектах (дедупликация и естественная сортировка `cid`);
  - текущий фонд с открытой перфорацией на других объектах;
  - одновременное срабатывание всех трёх агрегатов в порядке `[нет ИП]`, `[НЛД - ...]`, `[открыт. перф. - ...]`;
  - изоляцию по стволу `(field, well_name)`: НЛД/открытая перфорация на `303` не попадает в строку `303B1` и наоборот;
  - `стар. ствол` при наличии текущего ствола по `(field, parent, cid)` (`()`) и при его отсутствии (`[нет текущ. ствола]`, в т.ч. когда текущий ствол есть на другом объекте);
  - пустые агрегаты для строк со статусами `НЛД` и `открыт. перф.`.
- [x] Запустить `uv run pytest` — все тесты должны пройти перед Task 3.

### Task 3: Записать и оформить агрегаты в столбце R Excel-книги

**Files:**
- Modify: `app/core/services/reports/isobar/workbook.py`
- Modify: `tests/unit/reports/test_isobar_workbook.py`
- Modify: `tests/mocks/reporters.py`
- Modify: `tests/integration/test_reports.py`

- [x] В `workbook.py` добавить приватные функции `_inline_font(base_font, color)` и `_write_aggregates(cell, parts, base_font)`:
  - при пустом `parts` сбрасывать `cell.font = copy(base_font)` и оставлять `cell.value = None` (исключает наследование цвета/курсива от старых строк загруженного шаблона);
  - при одном элементе `parts` записывать строку в `cell.value` и применять копию `base_font` с `italic=True` и цветом элемента;
  - при нескольких элементах собирать `CellRichText`, чередуя `TextBlock(_inline_font(base_font, color), text)` и `TextBlock(_inline_font(base_font, None), AGGREGATE_SEPARATOR)` (весь текст курсивом, у каждого агрегата свой цвет, у разделителя ` + ` цвет базового шрифта шаблона).
- [x] В `_write_row()` передавать базовые шрифты колонок `COL_STATUS` и `COL_AGGREGATES` (из `styles`), сбрасывая `cell.font` в колонке `COL_STATUS` перед применением `_mark_synthetic_status()` и вызывая `_write_aggregates()` для `COL_AGGREGATES`.
- [x] Добавить в `tests/unit/reports/test_isobar_workbook.py` тесты `_write_aggregates`: пустое значение, одиночный агрегат (текст, курсив, цвет), несколько агрегатов (round-trip через `save_workbook` + `load_workbook` для плоского текста `"[нет ИП] + [НЛД - Бш, Вр] + [открыт. перф. - Тур]"` и `load_workbook(..., rich_text=True)` с проверкой текста, `i=True` и `color.rgb` каждого `TextBlock`), а также сброс шрифта при перезаписи ячейки шаблона.
- [x] Расширить `OfmIsobarMock` (`tests/mocks/reporters.py`) и `test_isobar_report` (`tests/integration/test_reports.py`) контрольными строками для проверки в итоговой книге:
  - текущего фонда с `has_open_perf=1` и пустой `R`;
  - текущего фонда с одиночным `[нет ИП]` (зелёный курсив);
  - текущего фонда с составным агрегатом (например, `[нет ИП] + [НЛД - ...] + [открыт. перф. - ...]` — проверка и плоского текста, и `CellRichText` с цветами блоков);
  - `стар. ствол` с текущим стволом на объекте (`R` пустая) и без текущего ствола (`[нет текущ. ствола]`, серый курсив);
  - строк `НЛД` и `открыт. перф.` (`R` пустая);
  - актуализировать `ws.max_row` и `ws.auto_filter.ref`, не ломая существующие проверки W1–W7 и диагностик.
- [x] Запустить `uv run pytest tests/unit/reports/ tests/integration/test_reports.py -k isobar`, затем полный `uv run pytest` — все тесты должны пройти перед Task 4.

### Task 4: Проверить SQL-запросы на реальной OFM/Oracle из Docker-контейнера (`worker.Dockerfile`)

**Files:**
- Verify: `app/infrastructure/db/dao/sql/reporters/querysets/isobar/open_perfs.py`
- Verify: `app/infrastructure/db/dao/sql/reporters/querysets/isobar/nld_perfs.py`
- Verify: `app/infrastructure/db/dao/sql/reporters/querysets/isobar/stock.py`

- [ ] Собрать (или переиспользовать) Docker-образ из `worker.Dockerfile` и запустить внутри контейнера (`--env-file .env`, с монтированием рабочей директории) проверку в thick-режиме Oracle Instant Client через `app.infrastructure.db.models.ofm.setup()` и `OfmIsobarReporter`.
- [ ] Проверить выполнение итогового `select_stock()` с актуальными `stock_date` и `on_date`: запрос выполняется без ошибок Oracle, возвращает колонку `has_open_perf` (`0`/`1`), дубли по `(field, well_name, cid)` не появились сверх ожидаемого.
- [ ] Проверить `select_open_wellbores()`: подтвердить, что ГИС-объект из `well_log_result_sublayers` (`interpreter IN (1, 3)`) подтягивается, fallback на `layer_id` срабатывает при отсутствии `reservoir` по ГИС, а при наличии непустого ГИС-объекта лишней строки по `layer_id` не образуется; зафиксировать наличие реальных кейсов расхождения `resolved_reservoir != layer_id`.
- [ ] Сверить выборку `select_nld_wellbores()` с контрольным SQL на основе запроса из `plan_overview.md` с сортировкой `KEEP (DENSE_RANK LAST ORDER BY WP2.CLOSE_DATE, WP2.COMP_DATE, WP2.REC_ID)` — расхождение по множеству `(uwi, layer_id)` должно быть 0.
- [ ] Проверить `has_open_perf` на реальном фонде: для строк текущего фонда (`is_current & is_fund`) `has_open_perf == 1` в точности тогда, когда тройка `(uwi, reservoir_id, bs_uwi)` присутствует в `select_open_wellbores()`.
- [ ] При выявлении любых расхождений или проблем с типами/производительностью в Oracle исправить запросы и повторно прогнать проверку в контейнере и `uv run pytest`.

### Task 5: Verify acceptance criteria

**Files:**
- Verify: все изменённые файлы из Task 1–Task 4.

- [ ] Запустить полный набор тестов: `uv run pytest`.
- [ ] Запустить линтер и проверку форматирования: `uv run ruff check --ignore EXE002 app/ tests/` (с проверкой, что без `--ignore EXE002` единственные замечания — артефакт прав 777 на WSL) и `uv run ruff format --check app/ tests/`.
- [ ] Запустить проверку типов: `uv run mypy app/`.
- [ ] Проверить покрытие тестами на изменённых модулях (`uv run coverage run -m pytest && uv run coverage report`) и убедиться в отсутствии регрессии относительно базового покрытия ветки и 80%+ покрытии новых/изменённых функций бизнес-логики.

### Task 6: Update documentation

**Files:**
- Modify: `docs/app/reports/isobar.md`
- Verify: docstrings и комментарии в изменённых модулях

- [ ] Обновить `docs/app/reports/isobar.md`, придерживаясь стиля ASD-STE100 на русском языке (короткие предложения в активном залоге, один факт на предложение, единообразная терминология, без SQL-выражений, имён таблиц/колонок и деталей Python-реализации):
  - в разделе «Формат выходных файлов» описать столбец `R`: значения `[нет ИП]`, `[НЛД - <объекты>]`, `[открыт. перф. - <объекты>]`, `[нет текущ. ствола]`, соединение нескольких агрегатов через ` + ` и выделение каждого фрагмента курсивом и цветом;
  - в разделе «Техническое описание» описать определение объекта открытой перфорации по пересечению с пропластками интерпретации ГИС и сохранение исходного объекта перфорации, если по ГИС объект не задан;
  - в разделе «Техническое описание» обновить правило для открытых НЛД-интервалов: учитывать все последующие перфорации того же объекта и ствола, которые полностью перекрывают исходный НЛД-интервал и выполнены не раньше даты его закрытия; последним считать событие с наибольшими датой закрытия, датой проведения и номером записи;
  - в разделе «Техническое описание» описать правила расчёта агрегатов столбца `R`: наличие открытых интервалов перфорации на текущем объекте, поиск НЛД и открытых перфораций на других объектах в пределах того же ствола, проверка наличия действующего ствола по родительской скважине и объекту для строк прежнего ствола.
- [ ] Проверить актуальность docstrings и соблюдение порядка модулей (`AGENTS.md`) во всех изменённых файлах; не менять `README.md` и `CLAUDE.md`/`AGENTS.md`, так как архитектура и общие паттерны проекта не менялись.

## Post-Completion

- Сформировать итоговый отчёт `СВОДНЫЙ_ИЗОБАРЫ_01.10.2026.xlsm` на реальных данных и визуально проверить отображение столбца `R` в Excel (цвета, курсив, составные агрегаты через ` + `, корректность фильтра `A1:BB<N>`).
