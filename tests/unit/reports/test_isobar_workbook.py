"""Тесты приведения текста и записи агрегатов «Изобары»."""

import re
import zipfile
from copy import copy
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet

from app.core.services.reports.isobar.columns import (
    AGGREGATE_NO_PERF_COLOR,
    AGGREGATE_SEPARATOR,
    SYNTHETIC_STATUS_COLORS,
)
from app.core.services.reports.isobar.workbook import (
    _cell_text,
    _write_aggregates,
)


def _base_font() -> Font:
    return Font(name="Calibri", sz=11, color="FF000000")


def _active_sheet(workbook: openpyxl.Workbook) -> Worksheet:
    sheet = workbook.active
    assert isinstance(sheet, Worksheet)
    return sheet


def _cell() -> Any:
    wb = openpyxl.Workbook()
    return _active_sheet(wb)["A1"]


def test_cell_text_rich_text_returns_plain_text() -> None:
    """Форматированная ячейка приводится к строке, чтобы читалась формула."""
    assert _cell_text(CellRichText("=A2*2")) == "=A2*2"


def test_cell_text_rich_text_runs_are_joined() -> None:
    """Фрагменты форматированной ячейки склеиваются в один текст."""
    assert _cell_text(CellRichText(["=A", "2*2"])) == "=A2*2"


def test_cell_text_plain_string_is_returned_as_is() -> None:
    """Обычная строка возвращается без изменений."""
    assert _cell_text("=A2*2") == "=A2*2"


def test_cell_text_none_and_non_text_are_none() -> None:
    """Пустая и нетекстовая ячейка не считается формулой."""
    assert _cell_text(None) is None
    assert _cell_text(42) is None


def test_write_aggregates_empty_resets_font_and_value() -> None:
    """Пустые агрегаты сбрасывают текст и оформление ячейки шаблона."""
    cell = _cell()
    old_font = copy(_base_font())
    old_font.italic = True
    old_font.color = "FFFF0000"
    cell.font = old_font
    cell.value = "старое значение"

    _write_aggregates(cell, (), _base_font())

    assert cell.value is None
    assert cell.font.italic is False
    assert cell.font.color.rgb == "FF000000"


def test_write_aggregates_single_part() -> None:
    """Одиночный агрегат пишется строкой, курсивом и своим цветом."""
    cell = _cell()

    _write_aggregates(
        cell,
        (("[нет ИП]", AGGREGATE_NO_PERF_COLOR),),
        _base_font(),
    )

    assert cell.value == "[нет ИП]"
    assert cell.font.italic is True
    assert cell.font.color.rgb == AGGREGATE_NO_PERF_COLOR


def test_write_aggregates_multiple_parts_round_trip(
    tmp_path: Path,
) -> None:
    """Составной агрегат сохраняет текст, курсив и цвет каждого фрагмента."""
    parts = (
        ("[нет ИП]", AGGREGATE_NO_PERF_COLOR),
        ("[НЛД - Бш, Вр]", SYNTHETIC_STATUS_COLORS["НЛД"]),
        ("[открыт. перф. - Тур]", SYNTHETIC_STATUS_COLORS["открыт. перф."]),
    )
    wb = openpyxl.Workbook()
    ws = _active_sheet(wb)
    _write_aggregates(ws["A1"], parts, _base_font())
    path = tmp_path / "aggregates.xlsx"
    wb.save(path)
    wb.close()

    flat_wb = openpyxl.load_workbook(path)
    assert (
        _active_sheet(flat_wb)["A1"].value
        == "[нет ИП] + [НЛД - Бш, Вр] + [открыт. перф. - Тур]"
    )
    flat_wb.close()

    rich_wb = openpyxl.load_workbook(path, rich_text=True)
    value = _active_sheet(rich_wb)["A1"].value
    assert isinstance(value, CellRichText)
    blocks = list(value)
    assert all(isinstance(block, TextBlock) for block in blocks)
    assert [block.text for block in blocks] == [
        "[нет ИП]",
        AGGREGATE_SEPARATOR,
        "[НЛД - Бш, Вр]",
        AGGREGATE_SEPARATOR,
        "[открыт. перф. - Тур]",
    ]
    assert all(block.font.i is True for block in blocks)
    assert [block.font.color.rgb for block in blocks] == [
        AGGREGATE_NO_PERF_COLOR,
        "FF000000",
        SYNTHETIC_STATUS_COLORS["НЛД"],
        "FF000000",
        SYNTHETIC_STATUS_COLORS["открыт. перф."],
    ]
    rich_wb.close()


def test_write_aggregates_cell_font_serializes_as_font(
    tmp_path: Path,
) -> None:
    """Шрифт ячейки R сериализуется тегом ``<font>``, а не ``<RPrElt>``.

    ``InlineFont`` в ``<fonts>`` даёт невалидный OOXML, из-за чего Excel
    считает файл повреждённым. Регрессия ловится по содержимому
    ``xl/styles.xml``.
    """
    wb = openpyxl.Workbook()
    ws = _active_sheet(wb)
    _write_aggregates(
        ws["A1"], (("[нет ИП]", AGGREGATE_NO_PERF_COLOR),), _base_font()
    )
    _write_aggregates(
        ws["A2"],
        (
            ("[нет ИП]", AGGREGATE_NO_PERF_COLOR),
            ("[НЛД - Бш]", SYNTHETIC_STATUS_COLORS["НЛД"]),
        ),
        _base_font(),
    )
    path = tmp_path / "aggregates.xlsx"
    wb.save(path)
    wb.close()

    with zipfile.ZipFile(path) as archive:
        styles = archive.read("xl/styles.xml").decode()
    fonts = re.search(r"<fonts.*?</fonts>", styles, re.DOTALL)
    assert fonts is not None
    assert "<RPrElt" not in fonts.group(0)
    assert "<font" in fonts.group(0)
