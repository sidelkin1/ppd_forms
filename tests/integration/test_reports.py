import logging
import re
import zipfile
from collections.abc import Awaitable, Callable
from datetime import date
from filecmp import cmpfiles
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
import structlog
from openpyxl import load_workbook

from app.common.config.models.paths import Paths
from app.core.models.dto import UneftFieldDB
from app.core.models.enums import WellTest
from app.core.services.reports import (
    fnv_report,
    inj_loss_report,
    isobar_report,
    matrix_report,
    oil_loss_report,
    opp_per_year_report,
    owc_resp_report,
    profile_report,
)
from app.core.services.reports import owc_resp as owc_resp_module
from app.core.services.reports.isobar.columns import SHEET as ISOBAR_SHEET
from app.core.services.reports.isobar.preparation import prepare_dataframe
from app.core.services.reports.owc_resp import (
    _NO_DATA,
    _NO_DATA_COLOR,
    _RN_VEGA_ON_DATE,
    _RN_VEGA_PRESSURE_CELL,
)
from app.core.utils.process_pool import ProcessPoolManager
from app.infrastructure.db.dao.sql.reporters import LocalBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import (
    isobar as isobar_querysets,
)
from app.infrastructure.holder import HolderDAO
from tests.fixtures.task_fixtures import (  # noqa
    task_owc_resp_complex,
    task_owc_resp_pressure,
    task_owc_resp_static,
)

_LIQUID_DENSITY = 0.8 * (1 - 20 / 100) + 1.1 * 20 / 100


def _filled_cells(module: Any, prefix: str) -> list[str]:
    """Ячейки, которые модуль записывает, по его же константам.

    Отбираются только координаты вида ``C36``: среди констант есть и
    имена листов («Интерпретация», «Давление»), они не ячейки.
    """
    return [
        value
        for name, value in vars(module).items()
        if name.startswith(prefix)
        and isinstance(value, str)
        and re.fullmatch(r"[A-Z]{1,3}\d+", value)
    ]


def _assert_no_empty_cells(
    ws: Any, cells: list[str], skipped: set[str]
) -> None:
    empty = [
        cell
        for cell in cells
        if cell not in skipped and ws[cell].value in (None, "")
    ]
    assert not empty, f"пустые ячейки в «{ws.title}»: {empty}"


def _assert_no_data_cells(
    ws: Any, cells: list[str], skipped: set[str]
) -> None:
    """Отсутствующие данные помечены «н/д» жирным красным."""
    marked = [
        cell
        for cell in cells
        if cell not in skipped and ws[cell].value == _NO_DATA
    ]
    assert marked, f"в «{ws.title}» нет ни одной ячейки «н/д»"
    for cell in marked:
        assert ws[cell].font.bold is True, cell
        assert ws[cell].font.color.rgb == _NO_DATA_COLOR, cell


@pytest.mark.parametrize(
    "dao,service,expected_report,resulted_report",
    [
        (
            "well_profile_reporter",
            profile_report,
            "profile_report.xlsx",
            "profile.xlsx",
        ),
        (
            "first_rate_inj_loss_reporter",
            inj_loss_report,
            "first_rate_inj_loss_report.xlsx",
            "inj_loss.xlsx",
        ),
        (
            "max_rate_inj_loss_reporter",
            inj_loss_report,
            "max_rate_inj_loss_report.xlsx",
            "inj_loss.xlsx",
        ),
        (
            "first_rate_oil_loss_reporter",
            oil_loss_report,
            "first_rate_oil_loss_report.xlsx",
            "oil_loss.xlsx",
        ),
        (
            "max_rate_oil_loss_reporter",
            oil_loss_report,
            "max_rate_oil_loss_report.xlsx",
            "oil_loss.xlsx",
        ),
        (
            "opp_per_year_reporter",
            opp_per_year_report,
            "opp_per_year_report.xlsx",
            "opp_per_year.xlsx",
        ),
        (
            "matrix_reporter",
            matrix_report,
            "matrix_report.xlsx",
            "matrix.xlsx",
        ),
    ],
)
@pytest.mark.asyncio(scope="session")
async def test_reports(
    pool_holder: HolderDAO,
    process_pool: ProcessPoolManager,
    tmp_path: Path,
    dao: str,
    service: Callable[..., Awaitable],
    expected_report: str,
    resulted_report: str,
    result_dir: Path,
):
    date_from = date(2000, 1, 1)
    date_to = date(2001, 1, 1)
    dao_: LocalBaseDAO = getattr(pool_holder, dao)
    if dao == "matrix_reporter":
        await service(
            tmp_path,
            date_from,
            date_to,
            1,
            12,
            [],
            date_to,
            dao_,
            process_pool,
            ",",
        )
    elif dao in (
        "opp_per_year_reporter",
        "first_rate_oil_loss_reporter",
        "max_rate_oil_loss_reporter",
    ):
        await service(tmp_path, date_from, date_to, dao_, process_pool)
    elif dao in (
        "first_rate_inj_loss_reporter",
        "max_rate_inj_loss_reporter",
    ):
        await service(
            tmp_path, date_from, date_to, True, dao_, process_pool, ","
        )
    else:
        await service(tmp_path, date_from, date_to, dao_, process_pool, ",")
    df_expected = pd.read_excel(result_dir / expected_report)
    df_actual = pd.read_excel(tmp_path / resulted_report)
    pd.testing.assert_frame_equal(df_actual, df_expected, atol=1e-4)


@pytest.mark.asyncio(scope="session")
async def test_isobar_local_queries(pool_holder: HolderDAO):
    reporter = pool_holder.local_isobar_reporter

    succeeded = await reporter.read_one(
        key="succeeded",
        date_from=date(2019, 1, 1),
        date_to=date(2021, 1, 1),
    )
    assert len(succeeded) == 2

    first = await reporter.read_previous(
        [("F1", "W1", date(2020, 1, 10), "R1")]
    )
    assert len(first) == 1
    assert first["reservoir"].item() == "R1"
    assert first["well_type"].item() == "НЕФ"
    assert first["well_status"].item() == "РАБ"

    # тот же замер и дата, но другой объект — своя запись
    second = await reporter.read_previous(
        [("F1", "W1", date(2020, 1, 10), "R2")]
    )
    assert len(second) == 1
    assert second["well_type"].item() == "НАГ"
    assert second["well_status"].item() == "НАК"

    # объекта нет в замерах — M/N не заполнятся
    unknown = await reporter.read_previous(
        [("F1", "W1", date(2020, 1, 10), "R3")]
    )
    assert unknown.empty

    missed = await reporter.read_previous(
        [("F1", "W1", date(2020, 5, 1), "R1")]
    )
    assert missed.empty

    empty = await reporter.read_previous([])
    assert empty.empty
    assert list(empty.columns) == list(isobar_querysets.PREV_COLUMNS)


@pytest.mark.asyncio(scope="session")
async def test_fnv_report(
    pool_holder: HolderDAO,
    tmp_path: Path,
    result_dir: Path,
    caplog,
):
    caplog.set_level(logging.DEBUG)
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(
        request_id="1234567890", user_id="test_user"
    )
    fnv_dir = result_dir / "fnv"
    field = UneftFieldDB(id=1, name="F1")
    min_radius = 0
    alternative = False
    await fnv_report(
        tmp_path,
        field,
        min_radius,
        alternative,
        pool_holder.fnv_reporter,
    )
    parts = ["/".join(file.parts[-2:]) for file in fnv_dir.glob("*/*.txt")]
    _, mismatch, errors = cmpfiles(tmp_path, fnv_dir, parts)
    assert not mismatch
    assert not errors


@pytest.mark.asyncio(scope="session")
@pytest.mark.parametrize(
    (
        "task_fixture,expected_plan,expected_actual,expected_goal,"
        "expected_bl,expected_bm,expected_bn,expected_bo,empty_depths"
    ),
    [
        (
            "task_owc_resp_static",
            "Pпл по Hст",
            "Hст",
            "Рпл",
            75,
            100,
            None,
            None,
            False,
        ),
        (
            "task_owc_resp_pressure",
            "Pпл",
            "Pпл",
            "Рпл",
            None,
            None,
            75,
            100,
            False,
        ),
        (
            "task_owc_resp_pressure",
            "Pпл",
            "Pпл",
            "Рпл",
            None,
            None,
            75,
            100,
            True,
        ),
        (
            "task_owc_resp_complex",
            "Сложное",
            "Сложное",
            "Рпл + ФЕС пласта",
            None,
            None,
            None,
            None,
            False,
        ),
    ],
)
async def test_owc_resp_report(
    holder_factory: Callable[..., HolderDAO],
    process_pool: ProcessPoolManager,
    paths: Paths,
    tmp_path: Path,
    request,
    task_fixture: str,
    expected_plan: str | None,
    expected_actual: str,
    expected_goal: str,
    expected_bl: float | None,
    expected_bm: float | None,
    expected_bn: float | None,
    expected_bo: float | None,
    empty_depths: bool,
):
    task = request.getfixturevalue(task_fixture)
    path = tmp_path / "owc_resp"
    path.mkdir()
    data_dir = paths.base_dir / "data"
    calculator_template = data_dir / "owc_resp_template.xlsx"
    analytics_template = data_dir / "analytics_template.xlsx"
    rn_vega_template = data_dir / "rn_vega_template.xlsx"
    holder = holder_factory(empty_depths=empty_depths)
    await owc_resp_report(
        path,
        calculator_template,
        analytics_template,
        rn_vega_template,
        task.field,
        task.reservoir,
        task.well,
        task.pressure,
        task.depth,
        task.well_test,
        task.on_date,
        holder.owc_resp_reporter,
        process_pool,
    )

    analytics = load_workbook(
        path / "analytics_template.xlsx", data_only=False
    )
    calc = load_workbook(path / "owc_resp_template.xlsx", data_only=False)

    analytics_ws = analytics["Лист1"]
    calc_ws = calc["Пересчет"]

    assert analytics_ws["AW5"].value == expected_plan
    assert analytics_ws["BD5"].value == expected_actual
    assert analytics_ws["AX5"].value == expected_goal
    assert analytics_ws["BE5"].value == "20.10.2025"
    assert analytics_ws["BF5"].value == "20.10.2025"
    assert analytics_ws["BL5"].value == expected_bl
    assert analytics_ws["BM5"].value == expected_bm
    assert analytics_ws["BN5"].value == expected_bn
    assert analytics_ws["BO5"].value == expected_bo
    if empty_depths:
        # наклон отсутствует — расчётные давления не определены
        assert analytics_ws["BY5"].value == _NO_DATA
        assert analytics_ws["BZ5"].value == _NO_DATA
    else:
        # плотность жидкости посчитана по пластовой плотности нефти
        assert analytics_ws["BY5"].value == pytest.approx(
            100 + 25 * _LIQUID_DENSITY / 10
        )
        assert analytics_ws["BZ5"].value == pytest.approx(
            100 + 35 * _LIQUID_DENSITY / 10
        )
    # во всех режимах в аналитике поверхностная плотность нефти
    assert analytics_ws["AL5"].value == pytest.approx(0.85)

    # калькулятор: пластовая плотность нефти в B12, формула B15 сохранена
    assert calc_ws["B12"].value == pytest.approx(0.8)
    assert calc_ws["B13"].value == pytest.approx(1.1)
    assert calc_ws["B14"].value == pytest.approx(20.0)
    assert calc_ws["B15"].value == "=B12*(1-B14/100)+B13*B14/100"

    complex_only = (
        "R5",
        "S5",
        "T5",
        "AE5",
        "AF5",
        "AG5",
        "AH5",
        "AI5",
        "AJ5",
        "AK5",
    )
    if task.well_test is WellTest.complex:
        assert analytics_ws["R5"].value == pytest.approx(95.0)
        assert analytics_ws["S5"].value == pytest.approx(12.0)
        assert analytics_ws["T5"].value == pytest.approx(30.0)
        assert analytics_ws["AE5"].value == pytest.approx(250.0)
        assert analytics_ws["AF5"].value == pytest.approx(150.0)
        assert analytics_ws["AG5"].value == pytest.approx(60.0)
        assert analytics_ws["AH5"].value == pytest.approx(2.5)
        assert analytics_ws["AI5"].value == pytest.approx(0.7)
        assert analytics_ws["AJ5"].value == "=AH5*(1-U5/100)+AI5*U5/100"
        assert analytics_ws["AK5"].value == pytest.approx(1.2)
        # ячейки static/pressure для complex остаются пустыми
        assert analytics_ws["BL5"].value is None
        assert analytics_ws["BM5"].value is None
        assert analytics_ws["BN5"].value is None
        assert analytics_ws["BO5"].value is None
    else:
        for cell in complex_only:
            assert analytics_ws[cell].value is None, cell

    archive = Path(f"{path}.zip")
    assert archive.exists()
    with zipfile.ZipFile(archive) as zip_file:
        names = set(zip_file.namelist())

    rn_vega_path = path / rn_vega_template.name
    assert ("rn_vega_template.xlsx" in names) is (
        task.well_test is WellTest.complex
    )
    if task.well_test is WellTest.complex:
        assert rn_vega_path.exists()
        rn_vega = load_workbook(rn_vega_path, data_only=False)
        interpretation = rn_vega["Интерпретация"]
        assert interpretation["C6"].value == "Workshop"
        assert interpretation["C7"].value == "FC1"
        assert interpretation["C8"].value == "F1"
        assert interpretation["C9"].value == "Pad 1"
        assert interpretation["C10"].value == "R1"
        assert interpretation["C11"].value == "W3"
        assert interpretation["C13"].value == "Production"
        assert interpretation["C14"].value == "Vertical"
        assert interpretation["C15"].value == "ESP"
        assert interpretation["C16"].value == pytest.approx(0.08)
        assert interpretation["C17"].value == pytest.approx(75.0)
        assert interpretation["C18"].value == "100.0-130.0"
        assert interpretation["C19"].value == pytest.approx(100.0)
        assert interpretation["C20"].value == pytest.approx(0.0)
        # пласты с ГРП из OFM не извлекаются — «н/д» для ручного заполнения
        frac_reservoirs = interpretation["C21"]
        assert frac_reservoirs.value == _NO_DATA
        assert frac_reservoirs.font.bold is True
        assert frac_reservoirs.font.color.rgb == _NO_DATA_COLOR
        assert interpretation["C22"].value.date() == date(2024, 6, 15)
        assert interpretation["C23"].value == pytest.approx(10.0)
        assert interpretation["C25"].value == "Working"
        assert interpretation["C27"].value == pytest.approx(95.0)
        assert interpretation["C28"].value == pytest.approx(30.0)
        assert interpretation["C29"].value == pytest.approx(12.0)
        assert interpretation["C30"].value == pytest.approx(20.0)
        assert interpretation["C32"].value == pytest.approx(100.0)
        assert interpretation["C35"].value == pytest.approx(0.00012)
        assert interpretation["C36"].value == pytest.approx(0.00004)
        assert interpretation["C38"].value == pytest.approx(250.0)
        assert interpretation["C39"].value == pytest.approx(40.0)
        assert interpretation["C41"].value == pytest.approx(150.0)
        assert interpretation["C42"].value == pytest.approx(60.0)
        assert interpretation["C43"].value == pytest.approx(2.5)
        assert interpretation["C44"].value == pytest.approx(0.7)
        assert interpretation["C46"].value == pytest.approx(1.2)
        assert interpretation["C49"].value == pytest.approx(0.85)
        assert interpretation["C50"].value == pytest.approx(1.1)
        assert interpretation["C51"].value == pytest.approx(0.8)
        assert interpretation["C61"].value == pytest.approx(75.0)
        assert interpretation["C62"].value == pytest.approx(0.0)

        pressures = rn_vega["Давление"]
        assert pressures["A2"].value.date() == task.on_date
        assert pressures["B2"].value == pytest.approx(100.0)
        # лист «Дебит» не изменяется
        rates = rn_vega["Дебит"]
        assert rates.max_row == 1
        assert rates["A1"].value == "Дата"
        assert rates["B1"].value == "Qж, м3/сут"
    else:
        assert not rn_vega_path.exists()


@pytest.mark.asyncio(scope="session")
async def test_owc_resp_report_without_rates(
    holder_factory: Callable[..., HolderDAO],
    process_pool: ProcessPoolManager,
    paths: Paths,
    tmp_path: Path,
    request,
):
    """NULL ТР/МЭР не удаляют строку свойств, а помечают ячейки «н/д»."""
    task = request.getfixturevalue("task_owc_resp_complex")
    holder = holder_factory(empty_rates=True)
    path = tmp_path / "owc_resp"
    path.mkdir()
    data_dir = paths.base_dir / "data"
    await owc_resp_report(
        path,
        data_dir / "owc_resp_template.xlsx",
        data_dir / "analytics_template.xlsx",
        data_dir / "rn_vega_template.xlsx",
        task.field,
        task.reservoir,
        task.well,
        task.pressure,
        task.depth,
        task.well_test,
        task.on_date,
        holder.owc_resp_reporter,
        process_pool,
    )

    analytics_ws = load_workbook(
        path / "analytics_template.xlsx", data_only=False
    )["Лист1"]
    # строка свойств сохранена, зависящие от дебитов ячейки помечены
    assert analytics_ws["F5"].value == task.well
    assert analytics_ws["AX5"].value == "Рпл + ФЕС пласта"
    assert analytics_ws["U5"].value == _NO_DATA
    for cell in ("R5", "S5", "T5"):
        assert analytics_ws[cell].value == _NO_DATA, cell

    calc_ws = load_workbook(path / "owc_resp_template.xlsx", data_only=False)[
        "Пересчет"
    ]
    assert calc_ws["B3"].value == f"{task.well}B1"
    assert calc_ws["B14"].value == _NO_DATA

    rn_vega = load_workbook(path / "rn_vega_template.xlsx", data_only=False)
    interpretation = rn_vega["Интерпретация"]
    for cell in ("C27", "C28", "C29", "C30"):
        assert interpretation[cell].value == _NO_DATA, cell
    # PVT-свойства не зависят от ТР/МЭР
    assert interpretation["C49"].value == pytest.approx(0.85)

    archive = Path(f"{path}.zip")
    assert archive.exists()
    with zipfile.ZipFile(archive) as zip_file:
        assert "rn_vega_template.xlsx" in zip_file.namelist()


@pytest.mark.asyncio(scope="session")
async def test_owc_resp_report_without_water_compressibility(
    holder_factory: Callable[..., HolderDAO],
    process_pool: ProcessPoolManager,
    paths: Paths,
    tmp_path: Path,
    request,
):
    """Отсутствие сжимаемости воды помечается «н/д» жирным красным.

    Пустая ячейка C36 выглядит как незаполненный шаблон, а формула общей
    сжимаемости C37 считает её нулём и даёт заниженный результат.
    """
    task = request.getfixturevalue("task_owc_resp_complex")
    holder = holder_factory(empty_water_compressibility=True)
    path = tmp_path / "owc_resp"
    path.mkdir()
    data_dir = paths.base_dir / "data"
    await owc_resp_report(
        path,
        data_dir / "owc_resp_template.xlsx",
        data_dir / "analytics_template.xlsx",
        data_dir / "rn_vega_template.xlsx",
        task.field,
        task.reservoir,
        task.well,
        task.pressure,
        task.depth,
        task.well_test,
        task.on_date,
        holder.owc_resp_reporter,
        process_pool,
    )

    rn_vega = load_workbook(path / "rn_vega_template.xlsx", data_only=False)
    cell = rn_vega["Интерпретация"]["C36"]
    assert cell.value == _NO_DATA
    assert cell.font.bold is True
    assert cell.font.color.rgb == _NO_DATA_COLOR

    # остальные PVT-свойства заполняются штатно
    interpretation = rn_vega["Интерпретация"]
    assert interpretation["C35"].value == pytest.approx(0.00012)
    assert interpretation["C49"].value == pytest.approx(0.85)


@pytest.mark.asyncio(scope="session")
async def test_owc_resp_report_without_bottom_perf(
    holder_factory: Callable[..., HolderDAO],
    process_pool: ProcessPoolManager,
    paths: Paths,
    tmp_path: Path,
    request,
):
    """Неполный интервал перфорации помечается «н/д», верх не теряется.

    При отсутствии только нижней границы строка ``top-bottom`` была бы
    ``"100.0-nan"``, поэтому интервал пишется целиком как «н/д».
    """
    task = request.getfixturevalue("task_owc_resp_complex")
    holder = holder_factory(missing_bottom_perf=True)
    path = tmp_path / "owc_resp"
    path.mkdir()
    data_dir = paths.base_dir / "data"
    await owc_resp_report(
        path,
        data_dir / "owc_resp_template.xlsx",
        data_dir / "analytics_template.xlsx",
        data_dir / "rn_vega_template.xlsx",
        task.field,
        task.reservoir,
        task.well,
        task.pressure,
        task.depth,
        task.well_test,
        task.on_date,
        holder.owc_resp_reporter,
        process_pool,
    )

    interpretation = load_workbook(
        path / "rn_vega_template.xlsx", data_only=False
    )["Интерпретация"]
    assert interpretation["C18"].value == _NO_DATA
    assert interpretation["C19"].value == pytest.approx(100.0)


@pytest.mark.asyncio(scope="session")
async def test_owc_resp_report_without_frac(
    holder_factory: Callable[..., HolderDAO],
    process_pool: ProcessPoolManager,
    paths: Paths,
    tmp_path: Path,
    request,
):
    """Без ГРП ячейки C21 и C22 остаются пустыми, остальное заполнено."""
    task = request.getfixturevalue("task_owc_resp_complex")
    holder = holder_factory(empty_frac=True)
    path = tmp_path / "owc_resp"
    path.mkdir()
    data_dir = paths.base_dir / "data"
    await owc_resp_report(
        path,
        data_dir / "owc_resp_template.xlsx",
        data_dir / "analytics_template.xlsx",
        data_dir / "rn_vega_template.xlsx",
        task.field,
        task.reservoir,
        task.well,
        task.pressure,
        task.depth,
        task.well_test,
        task.on_date,
        holder.owc_resp_reporter,
        process_pool,
    )

    interpretation = load_workbook(
        path / "rn_vega_template.xlsx", data_only=False
    )["Интерпретация"]
    assert interpretation["C21"].value is None
    assert interpretation["C22"].value is None
    # остальные ячейки, включая радиус скважины, заполняются штатно
    assert interpretation["C16"].value == pytest.approx(0.08)
    assert interpretation["C20"].value == pytest.approx(0.0)
    assert interpretation["C23"].value == pytest.approx(10.0)


@pytest.mark.asyncio(scope="session")
async def test_owc_resp_report_has_no_empty_cells(
    holder_factory: Callable[..., HolderDAO],
    process_pool: ProcessPoolManager,
    paths: Paths,
    tmp_path: Path,
    request,
):
    """Отсутствующие в OFM параметры помечаются «н/д», а не остаются пустыми.

    Проверяются все ячейки, которые код пишет, по константам самого модуля:
    новая запись без обработки отсутствующего значения сразу провалит тест.
    Исключения — куст скважины и ячейки, неприменимые к виду исследования.
    """
    task = request.getfixturevalue("task_owc_resp_complex")
    holder = holder_factory(empty_optional=True)
    path = tmp_path / "owc_resp"
    path.mkdir()
    data_dir = paths.base_dir / "data"
    await owc_resp_report(
        path,
        data_dir / "owc_resp_template.xlsx",
        data_dir / "analytics_template.xlsx",
        data_dir / "rn_vega_template.xlsx",
        task.field,
        task.reservoir,
        task.well,
        task.pressure,
        task.depth,
        task.well_test,
        task.on_date,
        holder.owc_resp_reporter,
        process_pool,
    )

    calc = load_workbook(path / "owc_resp_template.xlsx")["Пересчет"]
    analytics = load_workbook(path / "analytics_template.xlsx")["Лист1"]
    rn_vega = load_workbook(path / "rn_vega_template.xlsx")
    interpretation = rn_vega["Интерпретация"]
    pressures = rn_vega["Давление"]

    # куст и ячейки ГРП — единственные, что остаются пустыми
    assert analytics["G5"].value is None
    assert interpretation["C9"].value is None
    assert interpretation["C21"].value is None
    assert interpretation["C22"].value is None

    # BL5/BM5/BN5/BO5 относятся к Hст/Pпл и к «Сложному» не применимы
    not_applicable = {"G5", "BL5", "BM5", "BN5", "BO5"}
    # A2 и B2 лежат на листе «Давление», а не на «Интерпретации»
    pressure_cells = {_RN_VEGA_ON_DATE, _RN_VEGA_PRESSURE_CELL}
    interpretation_cells = [
        cell
        for cell in _filled_cells(owc_resp_module, "_RN_VEGA_")
        if cell not in pressure_cells
    ]

    _assert_no_empty_cells(
        calc, _filled_cells(owc_resp_module, "_CALCULATOR_"), set()
    )
    _assert_no_empty_cells(
        analytics,
        _filled_cells(owc_resp_module, "_ANALYTICS_"),
        not_applicable,
    )
    _assert_no_empty_cells(
        interpretation, interpretation_cells, {"C9", "C21", "C22"}
    )
    _assert_no_empty_cells(
        pressures,
        [_RN_VEGA_ON_DATE, _RN_VEGA_PRESSURE_CELL],
        set(),
    )

    for ws, cells, skipped in (
        (calc, _filled_cells(owc_resp_module, "_CALCULATOR_"), set()),
        (
            analytics,
            _filled_cells(owc_resp_module, "_ANALYTICS_"),
            not_applicable,
        ),
        (interpretation, interpretation_cells, {"C9", "C21", "C22"}),
    ):
        _assert_no_data_cells(ws, cells, skipped)

    # входы формул, где пустая ячейка считалась бы нулём, помечены «н/д»
    for cell in ("B12", "B13", "B14"):
        assert calc[cell].value == _NO_DATA, cell
    for cell in ("C35", "C36"):
        assert interpretation[cell].value == _NO_DATA, cell
    for cell in ("AH5", "AI5", "U5"):
        assert analytics[cell].value == _NO_DATA, cell

    # формулы шаблонов не затёрты текстом
    assert calc["B15"].value == "=B12*(1-B14/100)+B13*B14/100"
    assert interpretation["C37"].value == "=C35*(1-C30/100)+C36*C30/100"
    assert analytics["AJ5"].value == "=AH5*(1-U5/100)+AI5*U5/100"


@pytest.mark.asyncio(scope="session")
async def test_isobar_report(
    tmp_path: Path,
    process_pool: ProcessPoolManager,
    templates_dir: Path,
    holder_factory: Callable[..., HolderDAO],
):
    template = templates_dir / "isobar_template.xlsx"
    holder = holder_factory(path=template)
    result = tmp_path / "result"
    result.mkdir()
    await isobar_report(
        result,
        template,
        date(2026, 7, 1),
        date(2026, 10, 1),
        date(2026, 9, 1),
        holder.isobar_reporter,
        process_pool,
    )

    assert Path(str(result) + ".zip").exists()
    book = result / "СВОДНЫЙ_ИЗОБАРЫ_01.10.2026.xlsx"
    assert book.exists()
    wb = load_workbook(book)
    ws = wb[ISOBAR_SHEET]
    assert ws.max_row == 7
    assert ws.auto_filter.ref == "A1:BB7"

    # W1: старые значения в J-N, квартальный замер обновил O-Q и AC-AE
    assert ws["C2"].value == "F1"
    assert ws["D2"].value == "R1"
    assert ws["E2"].value == "W1"
    assert ws["F2"].value == "неф"
    assert ws["G2"].value == "раб."
    assert ws["H2"].value == "=IF(O2>0,O2,AN2)"
    assert ws["AF2"].value == '=IF(AND(J2>0,O2>0),O2-J2,"-")'
    assert ws["I2"].value == pytest.approx(95.0)
    assert ws["J2"].value == pytest.approx(100.0)
    assert ws["K2"].value.date() == date(2026, 2, 1)
    assert ws["L2"].value == "КВД"
    assert ws["M2"].value == "НЕФ"
    assert ws["N2"].value == "РАБ"
    assert ws["O2"].value == pytest.approx(105.0)
    assert ws["P2"].value.date() == date(2026, 8, 1)
    assert ws["Q2"].value == "КВД"
    assert ws["AC2"].value == pytest.approx(90.0)
    assert ws["AD2"].value.date() == date(2026, 8, 1)
    assert ws["AE2"].value == "КВУ"
    assert ws["AH2"].value == pytest.approx(60.0)
    assert ws["R2"].value is None

    # W2: замер сделан на стволе W2B1, поэтому в строке W2 его нет
    assert ws["E3"].value == "W2"
    assert ws["H3"].value == "=IF(O3>0,O3,AN3)"
    assert ws["I3"].value is None
    assert ws["J3"].value is None
    assert ws["K3"].value is None
    assert ws["M3"].value is None
    assert ws["N3"].value is None
    assert ws["O3"].value is None
    assert ws["P3"].value is None
    assert ws["Q3"].value is None
    assert ws["AC3"].value is None
    assert ws["AD3"].value is None
    assert ws["AH3"].value == pytest.approx(70.0)

    # W2B1: квартальный замер привязался к стволу, работавшему на его дату
    assert ws["E4"].value == "W2B1"
    assert ws["G4"].value == "[стар. ствол]"
    assert ws["H4"].value == "=IF(O4>0,O4,AN4)"
    assert ws["AF4"].value == '=IF(AND(J4>0,O4>0),O4-J4,"-")'
    assert ws["I4"].value is None
    assert ws["J4"].value is None
    assert ws["O4"].value == pytest.approx(111.0)
    assert ws["P4"].value.date() == date(2026, 8, 1)
    assert ws["Q4"].value == "КВД"
    assert ws["AC4"].value == pytest.approx(80.0)
    assert ws["AD4"].value.date() == date(2026, 8, 1)
    assert ws["AE4"].value == "КВУ"
    assert ws["AH4"].value == pytest.approx(70.0)

    # W3: квартальных замеров нет — старые значения перенесены в O-Q;
    # AC-AE из сводной не переносятся (только новые квартальные замеры)
    assert ws["E5"].value == "W3"
    assert ws["J5"].value == pytest.approx(98.0)
    assert ws["K5"].value.date() == date(2026, 4, 1)
    assert ws["M5"].value == "НЕФ"
    assert ws["N5"].value == "РАБ"
    assert ws["O5"].value == pytest.approx(98.0)
    assert ws["P5"].value.date() == date(2026, 4, 1)
    assert ws["Q5"].value == "КВД"
    assert ws["AC5"].value is None
    assert ws["AD5"].value is None
    assert ws["AE5"].value is None
    assert ws["AH5"].value == pytest.approx(80.0)

    # W6: ствол с открытым НЛД-интервалом; давлений техрежима нет.
    # Статус синтетический: в скобках, курсивом и красным.
    assert ws["E6"].value == "W6"
    assert ws["F6"].value == "неф"
    assert ws["G6"].value == "[НЛД]"
    assert ws["G6"].font.italic is True
    assert ws["G6"].font.color.rgb == "FFFF0000"
    assert ws["I6"].value is None
    assert ws["J6"].value is None
    assert ws["O6"].value is None
    assert ws["AH6"].value == pytest.approx(90.0)

    # W7: обычная открытая перфорация без строки в фонде.
    # Статус синтетический: в скобках, курсивом и синим.
    assert ws["E7"].value == "W7"
    assert ws["F7"].value == "наг"
    assert ws["G7"].value == "[открыт. перф.]"
    assert ws["G7"].font.italic is True
    assert ws["G7"].font.color.rgb == "FF2E75B6"
    assert ws["I7"].value is None
    assert ws["J7"].value is None
    assert ws["O7"].value is None
    assert ws["AH7"].value == pytest.approx(100.0)
    wb.close()

    state_misses = result / "СВОДНЫЙ_ИЗОБАРЫ_01.10.2026_нет_данных_гдис.csv"
    assert state_misses.exists()
    text = state_misses.read_text(encoding="utf-8-sig")
    header = text.splitlines()[0]
    assert "Вид исследования" in header
    assert "Рпл" in header
    assert "Хар-р работы" not in header
    assert "W4" in text
    assert "W5" in text
    assert "97.0" in text

    # строки сводной с Рпл, которым нет пары в фонде (W4, W5)
    lost_previous = (
        result / "СВОДНЫЙ_ИЗОБАРЫ_01.10.2026_нет_в_фонде_сводная.csv"
    )
    assert lost_previous.exists()
    text = lost_previous.read_text(encoding="utf-8-sig")
    assert "W4" in text
    assert "W5" in text
    assert "97.0" in text

    # текущие замеры из welltest все попали в фонд — файла нет
    lost_tests = result / "СВОДНЫЙ_ИЗОБАРЫ_01.10.2026_нет_в_фонде_welltest.csv"
    assert not lost_tests.exists()


@pytest.mark.asyncio(scope="session")
async def test_isobar_previous_reservoir_mapping(
    templates_dir: Path,
    holder_factory: Callable[..., HolderDAO],
):
    """D файла после reservoir_mapper совпадает с cid (в т.ч. «(Руд)»)."""
    template = templates_dir / "isobar_previous.xlsx"
    holder = holder_factory(path=template)
    previous = await holder.file_isobar_reporter.read_previous()
    assert previous["reservoir"].tolist() == ["Тур"]

    tests_columns = [
        "field",
        "well",
        "reservoir",
        "branch",
        "well_test",
        "end_date",
        "resp_owc",
        "curator",
    ]
    dfs = {
        "stock": pd.DataFrame(
            {
                "field": ["Заборское"],
                "well_name": ["206"],
                "parent": ["206"],
                "reservoir": ["турнейский(рудинский)"],
                "cid": ["Тур"],
                "type_": ["неф"],
                "status": ["раб."],
                "p_init": [150.0],
                "p_bubble": [60.0],
            }
        ),
        "succeeded": pd.DataFrame(columns=tests_columns),
        "failed": pd.DataFrame(columns=tests_columns),
        "perfs": pd.DataFrame(
            columns=[
                "field",
                "well",
                "reservoir",
                "branch",
                "comp_date",
                "close_date",
            ]
        ),
        "prev_values": previous,
        "prev_state": pd.DataFrame(
            columns=[
                "field",
                "well",
                "end_date",
                "reservoir",
                "well_type",
                "well_status",
            ]
        ),
    }
    df = prepare_dataframe(dfs)
    assert df.loc[0, "prev_date"] == date(2026, 6, 1)
    assert df.loc[0, "prev_resp"] == pytest.approx(150.0)
    assert df.loc[0, "prev_well_test"] == "КВД"
