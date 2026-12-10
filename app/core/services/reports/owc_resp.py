import asyncio
from copy import copy
from datetime import date
from pathlib import Path
from shutil import make_archive
from typing import Any, cast

import numpy as np
import openpyxl
import pandas as pd
from openpyxl.cell.cell import Cell
from openpyxl.styles import Color, Font
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.writer.excel import save_workbook

from app.core.models.dto import WellTestResult
from app.core.models.dto.db.field_list import UneftFieldDB
from app.core.models.dto.db.reservoir_list import UneftReservoirDB
from app.core.models.enums import (
    WELL_TEST_NAMES,
    WELL_TEST_PURPOSES,
    WellTest,
)
from app.core.services.reports.well_test import generate_well_test_report
from app.core.utils.process_pool import ProcessPoolManager
from app.infrastructure.db.dao.complex.reporters import (
    WellTestHistoryReporter,
)
from app.infrastructure.db.dao.sql.reporters import OwcRespReporter

_CALCULATOR_FIELD = "B1"
_CALCULATOR_RESERVOIR = "B2"
_CALCULATOR_WELL_NAME = "B3"
_CALCULATOR_WELL_MODE = "B4"
_CALCULATOR_ELEVATION = "B5"
_CALCULATOR_OWC_ABS_DEPTH = "B6"
_CALCULATOR_TOP_PERF_DEPTH = "B7"
_CALCULATOR_MEASURED_PRESSURE = "B8"
_CALCULATOR_MEASURED_DEPTH = "B9"
_CALCULATOR_RESERVOIR_OIL_DENSITY = "B12"
_CALCULATOR_WATER_DENSITY = "B13"
_CALCULATOR_WATERCUT = "B14"

_ANALYTICS_REGION = "B5"
_ANALYTICS_WORKSHOP = "C5"
_ANALYTICS_FIELD = "E5"
_ANALYTICS_WELL_NAME = "F5"
_ANALYTICS_WELL_PAD = "G5"
_ANALYTICS_RESERVOIR = "I5"
_ANALYTICS_WELL_MODE = "J5"
_ANALYTICS_WELLBORE = "K5"
_ANALYTICS_WELL_LIFT = "L5"
_ANALYTICS_TOP_PERF_DEPTH = "M5"
_ANALYTICS_TOP_PERF_OFFSET = "N5"
_ANALYTICS_BHP = "R5"
_ANALYTICS_OIL_RATE = "S5"
_ANALYTICS_LIQ_RATE = "T5"
_ANALYTICS_WATERCUT = "U5"
_ANALYTICS_WELL_STATUS = "V5"
_ANALYTICS_INIT_RESP = "AE5"
_ANALYTICS_BUBBLE_RESP = "AF5"
_ANALYTICS_GAS_FACTOR = "AG5"
_ANALYTICS_OIL_VISCOSITY = "AH5"
_ANALYTICS_WATER_VISCOSITY = "AI5"
_ANALYTICS_LIQUID_VISCOSITY = "AJ5"
_ANALYTICS_OIL_FVF = "AK5"
_ANALYTICS_SURFACE_OIL_DENSITY = "AL5"
_ANALYTICS_WATER_DENSITY = "AM5"
_ANALYTICS_WELL_TEST_PLAN = "AW5"
_ANALYTICS_WELL_TEST_GOAL = "AX5"
_ANALYTICS_WELL_TEST_ACTUAL = "BD5"
_ANALYTICS_WELL_TEST_START_DATE = "BE5"
_ANALYTICS_WELL_TEST_END_DATE = "BF5"
_ANALYTICS_STATIC_LEVEL_DEPTH = "BL5"
_ANALYTICS_ANNULAR_PRESSURE = "BM5"
_ANALYTICS_MEASURED_DEPTH = "BN5"
_ANALYTICS_MEASURED_PRESSURE = "BO5"
_ANALYTICS_TOP_PERF_PRESSURE = "BY5"
_ANALYTICS_OWC_PRESSURE = "BZ5"

_RN_VEGA_INTERPRETATION = "Интерпретация"
_RN_VEGA_PRESSURE_SHEET = "Давление"
_RN_VEGA_WORKSHOP = "C6"
_RN_VEGA_FIELD_CODE = "C7"
_RN_VEGA_FIELD = "C8"
_RN_VEGA_PAD = "C9"
_RN_VEGA_RESERVOIR = "C10"
_RN_VEGA_WELL = "C11"
_RN_VEGA_WELL_MODE = "C13"
_RN_VEGA_WELLBORE = "C14"
_RN_VEGA_WELL_LIFT = "C15"
_RN_VEGA_WELL_RADIUS = "C16"
_RN_VEGA_DEPTH = "C17"
_RN_VEGA_PERF_INTERVAL = "C18"
_RN_VEGA_TOP_PERF = "C19"
_RN_VEGA_TOP_PERF_OFFSET = "C20"
_RN_VEGA_FRAC_RESERVOIRS = "C21"
_RN_VEGA_LATEST_FRAC_DATE = "C22"
_RN_VEGA_ELEVATION = "C23"
_RN_VEGA_WELL_STATUS = "C25"
_RN_VEGA_BHP = "C27"
_RN_VEGA_LIQ_RATE = "C28"
_RN_VEGA_OIL_RATE = "C29"
_RN_VEGA_WATERCUT = "C30"
_RN_VEGA_OWC_ABS_DEPTH = "C32"
_RN_VEGA_OIL_COMPRESSIBILITY = "C35"
_RN_VEGA_WATER_COMPRESSIBILITY = "C36"
_RN_VEGA_INIT_RESP = "C38"
_RN_VEGA_RESERVOIR_TEMPERATURE = "C39"
_RN_VEGA_BUBBLE_RESP = "C41"
_RN_VEGA_GAS_FACTOR = "C42"
_RN_VEGA_OIL_VISCOSITY = "C43"
_RN_VEGA_WATER_VISCOSITY = "C44"
_RN_VEGA_OIL_FVF = "C46"
_RN_VEGA_SURFACE_OIL_DENSITY = "C49"
_RN_VEGA_WATER_DENSITY = "C50"
_RN_VEGA_RESERVOIR_OIL_DENSITY = "C51"
_RN_VEGA_MEASURED_DEPTH = "C61"
_RN_VEGA_DEPTH_OFFSET = "C62"
_RN_VEGA_ON_DATE = "A2"
_RN_VEGA_PRESSURE_CELL = "B2"

_NO_DATA = "н/д"
_NO_DATA_COLOR = "FFFF0000"

_WELL_TEST_COMPLEX = "Сложное"


def _write_no_data(cell: Cell) -> None:
    """Отметить отсутствующее в OFM значение.

    Пустая ячейка выглядит как незаполненный шаблон, а зависимые формулы
    (общая сжимаемость системы, Кпр) молча считают её нулём и дают
    заниженный результат. Поэтому «н/д» пишется явно и выделяется жирным
    красным — и в листовых ячейках, и во входах формул шаблона.
    """
    cell.value = _NO_DATA
    font = cast(Font, copy(cell.font))
    font.bold = True
    font.color = Color(rgb=_NO_DATA_COLOR)
    cell.font = font


def _write_value(cell: Cell, value: Any, *, allow_empty: bool = False) -> None:
    """Записать параметр; отсутствующее значение пометить «н/д».

    ``allow_empty`` оставлен для куста скважины: по нему отсутствие
    значения неотличимо от «куста нет», поэтому ячейка просто остаётся
    пустой.
    """
    if pd.isna(value):
        if allow_empty:
            cell.value = None
        else:
            _write_no_data(cell)
    else:
        cell.value = value


def _write_perf_interval(cell: Cell, top_perf: Any, bottom_perf: Any) -> None:
    """Интервал перфорации строкой; при неполных данных — «н/д»."""
    if pd.isna(top_perf) or pd.isna(bottom_perf):
        _write_no_data(cell)
    else:
        cell.value = f"{top_perf}-{bottom_perf}"


def _write_frac_info(ws: Worksheet, latest_frac_date: Any) -> None:
    """Заполнить ячейки ГРП; без ГРП обе остаются пустыми.

    Перечень пластов с ГРП из OFM пока не извлекается, поэтому при
    наличии ГРП в C21 пишется «н/д» жирным красным — сигнал дозаполнить
    вручную, — а в C22 — дата последнего ГРП.
    """
    if pd.isna(latest_frac_date):
        ws[_RN_VEGA_FRAC_RESERVOIRS].value = None
        ws[_RN_VEGA_LATEST_FRAC_DATE].value = None
    else:
        _write_no_data(ws[_RN_VEGA_FRAC_RESERVOIRS])
        ws[_RN_VEGA_LATEST_FRAC_DATE].value = pd.Timestamp(
            latest_frac_date
        ).date()


def _fill_calculator(ws: Worksheet, props: pd.DataFrame) -> None:
    _write_value(ws[_CALCULATOR_FIELD], props["field"].item())
    _write_value(ws[_CALCULATOR_RESERVOIR], props["reservoir"].item())
    _write_value(ws[_CALCULATOR_WELL_NAME], props["branch"].item())
    _write_value(ws[_CALCULATOR_WELL_MODE], props["well_mode"].item())
    _write_value(ws[_CALCULATOR_ELEVATION], props["elevation"].item())
    _write_value(ws[_CALCULATOR_OWC_ABS_DEPTH], props["abs_depth_owc"].item())
    _write_value(ws[_CALCULATOR_TOP_PERF_DEPTH], props["top_perf"].item())
    _write_value(ws[_CALCULATOR_MEASURED_PRESSURE], props["pressure"].item())
    _write_value(ws[_CALCULATOR_MEASURED_DEPTH], props["depth"].item())
    _write_value(
        ws[_CALCULATOR_RESERVOIR_OIL_DENSITY],
        props["reservoir_oil_density"].item(),
    )
    _write_value(ws[_CALCULATOR_WATER_DENSITY], props["water_density"].item())
    _write_value(ws[_CALCULATOR_WATERCUT], props["watercut"].item())


def _fill_depth(ws: Worksheet, depths: pd.DataFrame) -> None:
    for row in dataframe_to_rows(depths, index=False, header=False):
        ws.append(row)


def _fill_analytics(
    ws: Worksheet, props: pd.DataFrame, well_test: WellTest
) -> None:
    on_date = pd.to_datetime(props["on_date"]).dt.strftime("%d.%m.%Y").item()
    _write_value(ws[_ANALYTICS_REGION], props["region"].item())
    _write_value(ws[_ANALYTICS_WORKSHOP], props["workshop"].item())
    _write_value(ws[_ANALYTICS_FIELD], props["field"].item())
    _write_value(ws[_ANALYTICS_WELL_NAME], props["well"].item())
    # куст: отсутствие в OFM неотличимо от «куста нет» — оставляем пусто
    _write_value(
        ws[_ANALYTICS_WELL_PAD], props["pad"].item(), allow_empty=True
    )
    _write_value(ws[_ANALYTICS_RESERVOIR], props["reservoir"].item())
    _write_value(ws[_ANALYTICS_WELL_MODE], props["well_mode"].item())
    _write_value(ws[_ANALYTICS_WELLBORE], props["wellbore"].item())
    _write_value(ws[_ANALYTICS_WELL_LIFT], props["well_lift"].item())
    _write_value(ws[_ANALYTICS_TOP_PERF_DEPTH], props["top_perf"].item())
    _write_value(
        ws[_ANALYTICS_TOP_PERF_OFFSET], props["top_perf_offset"].item()
    )
    _write_value(ws[_ANALYTICS_WATERCUT], props["watercut"].item())
    _write_value(ws[_ANALYTICS_WELL_STATUS], props["well_status"].item())
    _write_value(
        ws[_ANALYTICS_SURFACE_OIL_DENSITY],
        props["surface_oil_density"].item(),
    )
    _write_value(ws[_ANALYTICS_WATER_DENSITY], props["water_density"].item())
    _write_value(ws[_ANALYTICS_WELL_TEST_START_DATE], on_date)
    _write_value(ws[_ANALYTICS_WELL_TEST_END_DATE], on_date)
    _write_value(
        ws[_ANALYTICS_TOP_PERF_PRESSURE], props["top_perf_pressure"].item()
    )
    _write_value(ws[_ANALYTICS_OWC_PRESSURE], props["owc_pressure"].item())
    # ниже — только ячейки, применимые к виду исследования: остальные
    # не «нет данных», а «не применимо», поэтому остаются пустыми
    ws[_ANALYTICS_WELL_TEST_GOAL].value = WELL_TEST_PURPOSES[well_test]
    if well_test is WellTest.static_level:
        ws[_ANALYTICS_WELL_TEST_PLAN].value = "Pпл по Hст"
        ws[_ANALYTICS_WELL_TEST_ACTUAL].value = WELL_TEST_NAMES[well_test]
        _write_value(ws[_ANALYTICS_STATIC_LEVEL_DEPTH], props["depth"].item())
        _write_value(ws[_ANALYTICS_ANNULAR_PRESSURE], props["pressure"].item())
    elif well_test is WellTest.pressure:
        ws[_ANALYTICS_WELL_TEST_PLAN].value = WELL_TEST_NAMES[well_test]
        ws[_ANALYTICS_WELL_TEST_ACTUAL].value = WELL_TEST_NAMES[well_test]
        _write_value(ws[_ANALYTICS_MEASURED_DEPTH], props["depth"].item())
        _write_value(
            ws[_ANALYTICS_MEASURED_PRESSURE], props["pressure"].item()
        )
    elif well_test is WellTest.complex:
        ws[_ANALYTICS_WELL_TEST_PLAN].value = _WELL_TEST_COMPLEX
        ws[_ANALYTICS_WELL_TEST_ACTUAL].value = _WELL_TEST_COMPLEX
        _write_value(ws[_ANALYTICS_BHP], props["tr_bhp"].item())
        _write_value(ws[_ANALYTICS_OIL_RATE], props["oil_rate"].item())
        _write_value(ws[_ANALYTICS_LIQ_RATE], props["liq_rate"].item())
        _write_value(ws[_ANALYTICS_INIT_RESP], props["init_resp"].item())
        _write_value(ws[_ANALYTICS_BUBBLE_RESP], props["bubble_resp"].item())
        _write_value(ws[_ANALYTICS_GAS_FACTOR], props["gas_factor"].item())
        _write_value(
            ws[_ANALYTICS_OIL_VISCOSITY], props["oil_viscosity"].item()
        )
        _write_value(
            ws[_ANALYTICS_WATER_VISCOSITY], props["water_viscosity"].item()
        )
        ws[_ANALYTICS_LIQUID_VISCOSITY].value = (
            f"={_ANALYTICS_OIL_VISCOSITY}*(1-{_ANALYTICS_WATERCUT}/100)"
            f"+{_ANALYTICS_WATER_VISCOSITY}*{_ANALYTICS_WATERCUT}/100"
        )
        _write_value(ws[_ANALYTICS_OIL_FVF], props["oil_fvf"].item())


def _fill_rn_vega(ws: Worksheet, pressure_ws: Worksheet, props: pd.DataFrame):
    top_perf = props["top_perf"].item()
    bottom_perf = props["bottom_perf"].item()
    _write_value(ws[_RN_VEGA_WORKSHOP], props["workshop"].item())
    _write_value(ws[_RN_VEGA_FIELD_CODE], props["field_code"].item())
    _write_value(ws[_RN_VEGA_FIELD], props["field"].item())
    # куст: отсутствие в OFM неотличимо от «куста нет» — оставляем пусто
    _write_value(ws[_RN_VEGA_PAD], props["pad"].item(), allow_empty=True)
    _write_value(ws[_RN_VEGA_RESERVOIR], props["reservoir"].item())
    _write_value(ws[_RN_VEGA_WELL], props["well"].item())
    _write_value(ws[_RN_VEGA_WELL_MODE], props["well_mode"].item())
    _write_value(ws[_RN_VEGA_WELLBORE], props["wellbore"].item())
    _write_value(ws[_RN_VEGA_WELL_LIFT], props["well_lift"].item())
    _write_value(ws[_RN_VEGA_WELL_RADIUS], props["well_radius"].item())
    _write_value(ws[_RN_VEGA_DEPTH], props["depth"].item())
    _write_perf_interval(ws[_RN_VEGA_PERF_INTERVAL], top_perf, bottom_perf)
    _write_value(ws[_RN_VEGA_TOP_PERF], top_perf)
    _write_value(ws[_RN_VEGA_TOP_PERF_OFFSET], props["top_perf_offset"].item())
    _write_frac_info(ws, props["latest_frac_date"].item())
    _write_value(ws[_RN_VEGA_ELEVATION], props["elevation"].item())
    _write_value(ws[_RN_VEGA_WELL_STATUS], props["well_status"].item())
    _write_value(ws[_RN_VEGA_BHP], props["tr_bhp"].item())
    _write_value(ws[_RN_VEGA_LIQ_RATE], props["liq_rate"].item())
    _write_value(ws[_RN_VEGA_OIL_RATE], props["oil_rate"].item())
    _write_value(ws[_RN_VEGA_WATERCUT], props["watercut"].item())
    _write_value(ws[_RN_VEGA_OWC_ABS_DEPTH], props["abs_depth_owc"].item())
    # сжимаемости входят в формулу общей сжимаемости системы (C37):
    # пустая ячейка считается нулём, поэтому отсутствие ГФХ помечается
    _write_value(
        ws[_RN_VEGA_OIL_COMPRESSIBILITY],
        props["oil_compressibility"].item(),
    )
    _write_value(
        ws[_RN_VEGA_WATER_COMPRESSIBILITY],
        props["water_compressibility"].item(),
    )
    _write_value(ws[_RN_VEGA_INIT_RESP], props["init_resp"].item())
    _write_value(
        ws[_RN_VEGA_RESERVOIR_TEMPERATURE],
        props["reservoir_temperature"].item(),
    )
    _write_value(ws[_RN_VEGA_BUBBLE_RESP], props["bubble_resp"].item())
    _write_value(ws[_RN_VEGA_GAS_FACTOR], props["gas_factor"].item())
    _write_value(ws[_RN_VEGA_OIL_VISCOSITY], props["oil_viscosity"].item())
    _write_value(ws[_RN_VEGA_WATER_VISCOSITY], props["water_viscosity"].item())
    _write_value(ws[_RN_VEGA_OIL_FVF], props["oil_fvf"].item())
    _write_value(
        ws[_RN_VEGA_SURFACE_OIL_DENSITY],
        props["surface_oil_density"].item(),
    )
    _write_value(ws[_RN_VEGA_WATER_DENSITY], props["water_density"].item())
    _write_value(
        ws[_RN_VEGA_RESERVOIR_OIL_DENSITY],
        props["reservoir_oil_density"].item(),
    )
    _write_value(ws[_RN_VEGA_MEASURED_DEPTH], props["depth"].item())
    _write_value(ws[_RN_VEGA_DEPTH_OFFSET], props["depth_offset"].item())
    _write_value(
        pressure_ws[_RN_VEGA_ON_DATE], props["on_date"].dt.date.item()
    )
    _write_value(pressure_ws[_RN_VEGA_PRESSURE_CELL], props["pressure"].item())


def _process_calculator(
    dfs: dict[str, pd.DataFrame], path: Path, template: Path
):
    result = path / template.name
    wb = None
    try:
        wb = openpyxl.load_workbook(template, rich_text=True)
        _fill_calculator(wb["Пересчет"], dfs["props"])
        _fill_depth(wb["Глубины"], dfs["depths"])
        save_workbook(wb, result)
    finally:
        if wb is not None:
            wb.close()


def _process_analytics(
    dfs: dict[str, pd.DataFrame],
    well_test: WellTest,
    path: Path,
    template: Path,
):
    result = path / template.name
    wb = None
    try:
        wb = openpyxl.load_workbook(template, rich_text=True)
        _fill_analytics(wb["Лист1"], dfs["props"], well_test)
        save_workbook(wb, result)
    finally:
        if wb is not None:
            wb.close()


def _process_rn_vega(dfs: dict[str, pd.DataFrame], path: Path, template: Path):
    result = path / template.name
    wb = None
    try:
        wb = openpyxl.load_workbook(template, rich_text=True)
        _fill_rn_vega(
            wb[_RN_VEGA_INTERPRETATION],
            wb[_RN_VEGA_PRESSURE_SHEET],
            dfs["props"],
        )
        save_workbook(wb, result)
    finally:
        if wb is not None:
            wb.close()


def _calc_pressures(
    props: pd.DataFrame, depths: pd.DataFrame, pressure: float, depth: float
) -> pd.DataFrame:
    props[["pressure", "depth"]] = pressure, depth
    props[["depth_offset", "top_perf_offset"]] = (
        np.interp(
            (depth, props["top_perf"].item()), depths["md"], depths["offset"]
        )
        if not depths.empty
        else (np.nan, np.nan)
    )
    props["liquid_density"] = (
        props["reservoir_oil_density"] * (1 - props["watercut"] / 100)
        + props["water_density"] * props["watercut"] / 100
    )
    props["top_perf_pressure"] = (
        props["pressure"]
        + (
            (props["top_perf"] - props["top_perf_offset"])
            - (props["depth"] - props["depth_offset"])
        )
        * props["liquid_density"]
        / 10
    )
    props["owc_pressure"] = (
        props["pressure"]
        + (
            props["abs_depth_owc"]
            - (props["depth"] - props["depth_offset"] - props["elevation"])
        )
        * props["liquid_density"]
        / 10
    )
    return props


def _check_props(
    props: pd.DataFrame,
    field: UneftFieldDB,
    reservoir: UneftReservoirDB,
    well: str,
    on_date: date,
) -> None:
    """Параметры пласта должны быть однозначны.

    Дальше ``props`` читается построчно через ``Series.item()``, поэтому
    пустая или неоднозначная выборка падает непонятной ошибкой pandas
    («can only convert an array of size 1 to a Python scalar»).
    """
    if len(props) == 1:
        return
    where = (
        f"скважине {well}, объекту «{reservoir.name}», "
        f"месторождению «{field.name}» на {on_date:%d.%m.%Y}"
    )
    if props.empty:
        raise ValueError(f"Нет данных по {where}")
    raise ValueError(
        f"Неоднозначные данные по {where}: найдено {len(props)} записей"
    )


async def _prepare_owc_resp_data(
    field: UneftFieldDB,
    reservoir: UneftReservoirDB,
    well: str,
    pressure: float,
    depth: float,
    on_date: date,
    dao: OwcRespReporter,
    pool: ProcessPoolManager,
) -> dict[str, pd.DataFrame]:
    """Загрузить и один раз пересчитать данные ``owc_resp``.

    Рассчитанные ``dfs`` переиспользуются и файлами ``owc_resp``, и
    шаблоном ГДИС, поэтому загрузка выделена отдельно от генерации.
    """
    dfs = await dao.read_all(
        field_id=field.id,
        reservoir_id=reservoir.id,
        well=well,
        on_date=on_date,
    )
    _check_props(dfs["props"], field, reservoir, well, on_date)
    dfs["props"] = await pool.run(
        _calc_pressures, dfs["props"], dfs["depths"], pressure, depth
    )
    return dfs


def _to_well_test_result(
    props: pd.DataFrame,
    reservoir: UneftReservoirDB,
    well_test: WellTest,
    on_date: date,
) -> WellTestResult:
    """Текущий замер для шаблона ГДИС из рассчитанных свойств ``owc_resp``.

    Чистый маппер без обращений к БД: вид исследования и цель берутся
    из общих маппингов ``WELL_TEST_NAMES`` / ``WELL_TEST_PURPOSES``,
    ствол уже вычислен в ``props``, а при пустой инклинометрии
    рассчитанное давление в ГВК приходит как ``NaN`` и переводится
    в ``None``.
    """
    owc_pressure = props["owc_pressure"].item()
    return cast(
        WellTestResult,
        {
            "field": props["field"].item(),
            "reservoir": reservoir.name.replace("(Руд)", ""),
            "report_reservoir": props["reservoir"].item(),
            "well": props["well"].item(),
            "branch": props["branch"].item(),
            "well_type": props["well_mode_sdes"].item(),
            "well_test": WELL_TEST_NAMES[well_test],
            "end_date": on_date,
            "permeability": None,
            "skin_factor": None,
            "resp_owc": None if pd.isna(owc_pressure) else float(owc_pressure),
            "prod_index": None,
            "frac_length": None,
            "reliability": None,
            "isobars": None,
            "purpose": WELL_TEST_PURPOSES[well_test],
        },
    )


async def generate_owc_resp_files(
    dfs: dict[str, pd.DataFrame],
    path: Path,
    calculator_template: Path,
    analytics_template: Path,
    rn_vega_template: Path,
    well_test: WellTest,
    pool: ProcessPoolManager,
) -> None:
    """Сформировать Excel-файлы ``owc_resp`` без упаковки в архив.

    Файлы заполняются параллельно; ошибка любого из них отменяет
    остальные (fail-fast), чтобы неполный набор не попадал в архив.
    """
    async with asyncio.TaskGroup() as tg:
        tg.create_task(
            pool.run(_process_calculator, dfs, path, calculator_template)
        )
        tg.create_task(
            pool.run(
                _process_analytics, dfs, well_test, path, analytics_template
            )
        )
        if well_test is WellTest.complex:
            tg.create_task(
                pool.run(_process_rn_vega, dfs, path, rn_vega_template)
            )


async def owc_resp_report(
    path: Path,
    calculator_template: Path,
    analytics_template: Path,
    rn_vega_template: Path,
    well_test_template: Path,
    well_test_arrow: Path,
    field: UneftFieldDB,
    reservoir: UneftReservoirDB,
    well: str,
    pressure: float,
    depth: float,
    well_test: WellTest,
    on_date: date,
    gtm_period: int,
    gdis_period: int,
    radius: float,
    dao: OwcRespReporter,
    well_test_dao: WellTestHistoryReporter,
    pool: ProcessPoolManager,
) -> None:
    """Отчёт ``owc_resp`` вместе с заполненным шаблоном ГДИС.

    Данные ``owc_resp`` загружаются и пересчитываются один раз, затем
    файлы отчёта и ``well_test_template.xlsx`` формируются параллельно
    (fail-fast: ошибка любой задачи отменяет остальные, архив не
    создаётся) и упаковываются одним ``make_archive``.
    """
    dfs = await _prepare_owc_resp_data(
        field, reservoir, well, pressure, depth, on_date, dao, pool
    )
    result = _to_well_test_result(dfs["props"], reservoir, well_test, on_date)
    async with asyncio.TaskGroup() as tg:
        tg.create_task(
            generate_owc_resp_files(
                dfs,
                path,
                calculator_template,
                analytics_template,
                rn_vega_template,
                well_test,
                pool,
            )
        )
        tg.create_task(
            generate_well_test_report(
                path,
                well_test_template,
                well_test_arrow,
                [result],
                gtm_period,
                gdis_period,
                radius,
                well_test_dao,
                pool,
            )
        )
    make_archive(str(path), "zip", root_dir=path)
