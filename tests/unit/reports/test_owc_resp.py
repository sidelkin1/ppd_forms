"""Маппинг рассчитанных данных ``owc_resp`` в текущий замер ГДИС."""

from datetime import date
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from app.core.models.dto import UneftReservoirDB, WellTestResult
from app.core.models.dto.db.field_list import UneftFieldDB
from app.core.models.enums import WellTest
from app.core.services.reports.owc_resp import (
    _check_props,
    _to_well_test_result,
)
from app.core.services.reports.well_test import _process_data
from app.infrastructure.db.dao.sql.reporters.ofm_well_test import PERF_COLUMNS

_HISTORY_COLUMNS = (
    "field",
    "well",
    "reservoir",
    "well_type",
    "well_test",
    "end_date",
    "resp_owc",
    "permeability",
    "skin_factor",
    "prod_index",
    "frac_length",
    "reliability",
    "layer",
)

_GTM_COLUMNS = (
    "field",
    "well",
    "reservoir",
    "well_type",
    "gtm_date",
    "gtm_name",
    "gtm_description",
)

_NEIGHB_COLUMNS = (
    "field",
    "well",
    "reservoir",
    "distance",
)

# локальная выборка соседних ГДИС (select_neighb_tests): «well_layer»
# приходит именно отсюда, а «distance» — из OFM-выборки соседей
_NEIGHB_TEST_COLUMNS = (
    "field",
    "well",
    "reservoir",
    "well_type",
    "well_test",
    "end_date",
    "resp_owc",
    "well_layer",
)

_ON_DATE = date(2025, 10, 20)


def _props(owc_pressure: float = 132.0) -> pd.DataFrame:
    """Рассчитанные свойства скважины после ``_calc_pressures``."""
    return pd.DataFrame(
        {
            "field": ["Котовское"],
            "well": ["303"],
            "branch": ["303B1"],
            "reservoir": ["Визейский горизонт (Руд)"],
            "well_mode_sdes": ["НЕФ"],
            "owc_pressure": [owc_pressure],
        }
    )


def _reservoir() -> UneftReservoirDB:
    return UneftReservoirDB(id=1, name="Вз(Руд)")


def _field() -> UneftFieldDB:
    return UneftFieldDB(id=1, name="Котовское")


def _result(
    well_test: WellTest, owc_pressure: float = 132.0
) -> WellTestResult:
    return _to_well_test_result(
        _props(owc_pressure), _reservoir(), well_test, _ON_DATE
    )


def _dfs() -> dict[str, pd.DataFrame]:
    """Данные шаблона ГДИС с пустой историей, ГТМ и соседями."""
    return {
        "tests": pd.DataFrame(columns=list(_HISTORY_COLUMNS)),
        "perfs": pd.DataFrame(columns=list(PERF_COLUMNS)),
        "gtms": pd.DataFrame(columns=list(_GTM_COLUMNS)),
        "pvt": pd.DataFrame(
            {"reservoir": ["Вз"], "p_init": [150.0], "p_bubble": [100.0]}
        ),
        "neighb_tests": pd.DataFrame(columns=list(_NEIGHB_TEST_COLUMNS)),
        "neighbs": pd.DataFrame(columns=list(_NEIGHB_COLUMNS)),
    }


@pytest.mark.parametrize(
    ("well_test", "expected_name", "expected_purpose"),
    [
        (WellTest.static_level, "Hст", "Pпл"),
        (WellTest.pressure, "Pпл", "Pпл"),
        (WellTest.complex, "ГДИС", "Pпл + ФЕС пласта"),
    ],
)
def test_to_well_test_result_maps_props(
    well_test: WellTest, expected_name: str, expected_purpose: str
) -> None:
    result = _result(well_test)

    assert result["field"] == "Котовское"
    # короткое имя объекта: суффикс «(Руд)» снят для локальной БД и OFM
    assert result["reservoir"] == "Вз"
    # полное описание объекта — для ячейки E5 листа «отчет»
    assert result["report_reservoir"] == "Визейский горизонт (Руд)"
    assert result["well"] == "303"
    assert result["branch"] == "303B1"
    assert result["well_type"] == "НЕФ"
    assert result["well_test"] == expected_name
    assert result["purpose"] == expected_purpose
    # Python date, а не pd.Timestamp
    assert result["end_date"] == _ON_DATE
    assert type(result["end_date"]) is date
    assert result["resp_owc"] == 132.0
    # в owc_resp отсутствуют — остаются пустыми
    assert result["permeability"] is None
    assert result["skin_factor"] is None
    assert result["prod_index"] is None
    assert result["frac_length"] is None
    assert result["reliability"] is None
    assert result["isobars"] is None
    # латинские H (U+0048) и P (U+0050) без кириллических Н/Р
    assert "Н" not in result["well_test"]
    assert "Р" not in result["purpose"]


@pytest.mark.parametrize("well_test", list(WellTest))
def test_to_well_test_result_nan_pressure_becomes_none(
    well_test: WellTest,
) -> None:
    """Пустая инклинометрия: NaN давления в ГВК переводится в None."""
    result = _result(well_test, owc_pressure=float("nan"))

    assert result["resp_owc"] is None


def test_to_well_test_result_fills_well_test_template(
    tmp_path: Path,
    well_test_template: Path,
    well_test_arrow: Path,
) -> None:
    """Замер из ``owc_resp`` совместим с ``_process_data`` на шаблоне.

    История ГДИС пустая — на листах только текущий замер.
    """
    result = _result(WellTest.static_level)
    _process_data(
        [result], _dfs(), tmp_path, well_test_template, well_test_arrow
    )

    wb = openpyxl.load_workbook(tmp_path / well_test_template.name)
    ws = wb["отчет"]
    assert ws["B3"].value == "Результаты Hст 303 Котовское\n20.10.2025"
    assert ws["E4"].value == "20.10.2025"
    assert ws["E5"].value == "Визейский горизонт (Руд)"
    assert ws["E6"].value == "Pпл"
    # строка текущего замера без пласта (история пустая);
    # номер скважины из одних цифр приводится к int для Excel
    assert ws["B10"].value == 303
    assert ws["C10"].value == "Hст"
    assert ws["D10"].value.date() == _ON_DATE
    assert ws["M10"].value == 132.0

    # «Лист1»: текущий замер со стволом
    data_ws = wb["Лист1"]
    assert data_ws["B2"].value == "303B1"
    assert data_ws["C2"].value == "Вз"


def test_to_well_test_result_without_resp_owc_fills_template(
    tmp_path: Path,
    well_test_template: Path,
    well_test_arrow: Path,
) -> None:
    """Без давления в ГВК строка замера всё равно попадает в шаблон."""
    result = _result(WellTest.complex, owc_pressure=float("nan"))
    _process_data(
        [result], _dfs(), tmp_path, well_test_template, well_test_arrow
    )

    wb = openpyxl.load_workbook(tmp_path / well_test_template.name)
    ws = wb["отчет"]
    assert ws["B3"].value == "Результаты ГДИС 303 Котовское\n20.10.2025"
    assert ws["E6"].value == "Pпл + ФЕС пласта"
    assert ws["B10"].value == 303
    assert ws["C10"].value == "ГДИС"
    # замер без давления: ячейка ряда давления пустая
    assert ws["M10"].value is None


def test_check_props_accepts_single_row() -> None:
    _check_props(_props(), _field(), _reservoir(), "303", _ON_DATE)


def test_check_props_rejects_empty_selection() -> None:
    with pytest.raises(ValueError, match="Нет данных по скважине 303"):
        _check_props(
            pd.DataFrame(columns=["field"]),
            _field(),
            _reservoir(),
            "303",
            _ON_DATE,
        )


def test_check_props_rejects_ambiguous_selection() -> None:
    props = pd.DataFrame({"field": ["Котовское", "Котовское"]})

    with pytest.raises(ValueError, match="Неоднозначные данные"):
        _check_props(props, _field(), _reservoir(), "303", _ON_DATE)
