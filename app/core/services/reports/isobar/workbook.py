"""Запись книги: формулы шаблона, строки и сохранение."""

import time
from collections.abc import Sequence
from copy import copy
from datetime import date
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.formula.translate import Translator
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.writer.excel import save_workbook

from .columns import (
    AGGREGATE_SEPARATOR,
    COL_AGGREGATES,
    COL_STATUS,
    DATE_COLUMNS,
    DATE_FORMAT,
    FIRST_ROW,
    LAST_COLUMN,
    REQUIRED_FORMULA_COLUMNS,
    SHEET,
    SKIP_FORMULA_COLUMNS,
    SYNTHETIC_STATUS_COLORS,
    VALUE_COLUMNS,
)
from .diagnostics import write_diagnostics
from .preparation import prepare_dataframe, prepare_tests


def _cell_text(value: Any) -> str | None:
    """Текст ячейки шаблона, включая форматированные фрагменты.

    Шаблон читается с ``rich_text=True``, поэтому ячейка с выделением
    приходит как ``CellRichText`` — список фрагментов, а не ``str``.
    Без приведения такая ячейка выглядела бы «не формулой» и отчёт
    падал бы на проверке обязательных колонок.
    """
    if isinstance(value, CellRichText):
        return str(value)
    if isinstance(value, str):
        return value
    return None


def _template_formulas(ws: Worksheet) -> dict[int, str]:
    """Формулы из строки-образца шаблона: номер колонки → формула.

    Колонки I и AH (показатели, которые считаются вручную) пропускаются.
    Проверяет, что обязательные формулы A, B, H на месте.
    """
    formulas: dict[int, str] = {}
    for column in range(1, LAST_COLUMN + 1):
        value = _cell_text(ws.cell(FIRST_ROW, column).value)
        if value is None or not value.startswith("="):
            continue
        if column in SKIP_FORMULA_COLUMNS:
            continue
        formulas[column] = value
    missing = [
        column for column in REQUIRED_FORMULA_COLUMNS if column not in formulas
    ]
    if missing:
        letters = ", ".join(
            get_column_letter(column) for column in sorted(missing)
        )
        raise ValueError(
            f"В строке 2 шаблона нет формул в колонках: {letters}"
        )
    return formulas


def _is_empty(value: Any) -> bool:
    """Пустое значение в колонке: None, NaN или NaT."""
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _style_parts(cell: Any) -> dict[str, Any]:
    """Оформление ячейки через публичное API openpyxl.

    Прямое копирование ``cell._style`` опирается на приватный атрибут
    ``StyleArray``, который не входит в публичный контракт библиотеки.
    """
    return {
        "font": copy(cell.font),
        "fill": copy(cell.fill),
        "border": copy(cell.border),
        "alignment": copy(cell.alignment),
        "number_format": cell.number_format,
        "protection": copy(cell.protection),
    }


def _apply_style(cell: Any, style: dict[str, Any]) -> None:
    cell.font = style["font"]
    cell.fill = style["fill"]
    cell.border = style["border"]
    cell.alignment = style["alignment"]
    cell.number_format = style["number_format"]
    cell.protection = style["protection"]


def _copy_styles(
    ws: Worksheet, row_number: int, styles: list[dict[str, Any]]
) -> None:
    """Копирует оформление образцовой строки на новую строку."""
    for column in range(1, LAST_COLUMN + 1):
        _apply_style(ws.cell(row_number, column), styles[column - 1])


def _mark_synthetic_status(cell: Any, color: str) -> None:
    """Синтетическое состояние: скобки, курсив и свой цвет.

    Так «стар. ствол», «НЛД» и «открыт. перф.» (состояния, которых нет
    в справочнике) видно на фоне обычных состояний скважины. Шрифт
    копируется целиком: подчёркивание и прочее оформление шаблона
    сохраняются.
    """
    font = copy(cell.font)
    font.italic = True
    font.color = color
    cell.font = font
    cell.value = f"[{cell.value}]"


def _inline_font(base_font: Any, color: str | None) -> InlineFont:
    """Курсивный шрифт фрагмента rich text с цветом или цветом шаблона."""
    font_color = copy(base_font.color) if color is None else color
    return InlineFont(
        rFont=base_font.name,
        charset=base_font.charset,
        family=base_font.family,
        b=base_font.b,
        i=True,
        strike=base_font.strike,
        outline=base_font.outline,
        shadow=base_font.shadow,
        condense=base_font.condense,
        extend=base_font.extend,
        color=font_color,
        sz=base_font.sz,
        u=base_font.u,
        vertAlign=base_font.vertAlign,
        scheme=base_font.scheme,
    )


def _aggregate_font(base_font: Any, color: str | None) -> Any:
    """Курсивный шрифт ячейки столбца R с цветом агрегата или шаблона.

    Для шрифта ячейки используется обычный ``Font``, а не ``InlineFont``:
    ``InlineFont`` сериализуется тегом ``RPrElt`` и внутри ``<fonts>``
    ``styles.xml`` даёт невалидный OOXML, из-за чего Excel считает файл
    повреждённым.
    """
    font = copy(base_font)
    font.italic = True
    if color is not None:
        font.color = color
    return font


def _write_aggregates(
    cell: Any,
    parts: Sequence[tuple[str, str]],
    base_font: Any,
) -> None:
    """Пишет агрегаты столбца R: текст, курсив и цвет каждого фрагмента."""
    if not parts:
        cell.font = copy(base_font)
        cell.value = None
        return
    if len(parts) == 1:
        text, color = parts[0]
        cell.value = text
        cell.font = _aggregate_font(base_font, color)
        return
    rich = CellRichText()
    for index, (text, color) in enumerate(parts):
        if index:
            rich.append(
                TextBlock(
                    _inline_font(base_font, None),
                    AGGREGATE_SEPARATOR,
                )
            )
        rich.append(TextBlock(_inline_font(base_font, color), text))
    cell.value = rich
    cell.font = _aggregate_font(base_font, None)


def _write_row(
    ws: Worksheet,
    row_number: int,
    row: Any,
    translators: dict[int, Translator],
    styles: list[dict[str, Any]],
) -> None:
    """Пишет строку отчёта: значения по колонкам и копии формул."""
    for column in range(1, LAST_COLUMN + 1):
        ws.cell(row_number, column).value = None
    for column, name in VALUE_COLUMNS.items():
        value = getattr(row, name)
        if _is_empty(value):
            continue
        cell = ws.cell(row_number, column)
        cell.value = value
        if column in DATE_COLUMNS:
            cell.number_format = DATE_FORMAT
    status_cell = ws.cell(row_number, COL_STATUS)
    status_cell.font = copy(styles[COL_STATUS - 1]["font"])
    color = SYNTHETIC_STATUS_COLORS.get(str(row.status))
    if color is not None:
        _mark_synthetic_status(status_cell, color)
    _write_aggregates(
        ws.cell(row_number, COL_AGGREGATES),
        row.aggregates,
        styles[COL_AGGREGATES - 1]["font"],
    )
    for column, translator in translators.items():
        letter = get_column_letter(column)
        ws.cell(row_number, column).value = translator.translate_formula(
            f"{letter}{row_number}"
        )


def _fill_workbook(
    df: pd.DataFrame, template: Path, target: Path
) -> dict[str, float]:
    """Заполняет копию шаблона строками отчёта и сохраняет её.

    Выполняется в отдельном процессе. Лишние строки образца удаляются,
    недостающие получают оформление образцовой строки. Возвращает
    тайминги по этапам.
    """
    timings: dict[str, float] = {}
    start = time.perf_counter()
    wb = openpyxl.load_workbook(template, keep_vba=True, rich_text=True)
    timings["time_load"] = round(time.perf_counter() - start, 1)
    try:
        if SHEET not in wb.sheetnames:
            raise ValueError(f"В файле отсутствует лист «{SHEET}»")
        ws = wb[SHEET]
        translators = {
            column: Translator(
                formula, f"{get_column_letter(column)}{FIRST_ROW}"
            )
            for column, formula in _template_formulas(ws).items()
        }
        styles = [
            _style_parts(ws.cell(FIRST_ROW, column))
            for column in range(1, LAST_COLUMN + 1)
        ]
        last_template_row = ws.max_row
        old_count = max(last_template_row - FIRST_ROW + 1, 0)
        start = time.perf_counter()
        for index, row in enumerate(df.itertuples(index=False)):
            row_number = FIRST_ROW + index
            if row_number > last_template_row:
                _copy_styles(ws, row_number, styles)
            _write_row(ws, row_number, row, translators, styles)
        timings["time_write"] = round(time.perf_counter() - start, 1)
        new_count = len(df)
        if new_count < old_count:
            start = time.perf_counter()
            ws.delete_rows(FIRST_ROW + new_count, old_count - new_count)
            timings["time_delete"] = round(time.perf_counter() - start, 1)
        # диапазон фильтра обновляется под итоговое число строк
        last_row = FIRST_ROW + new_count - 1 if new_count else FIRST_ROW - 1
        ws.auto_filter.ref = f"A1:{get_column_letter(LAST_COLUMN)}{last_row}"
        start = time.perf_counter()
        save_workbook(wb, target)
        timings["time_save"] = round(time.perf_counter() - start, 1)
    finally:
        wb.close()
    return timings


def process_workbook(
    dfs: dict[str, pd.DataFrame],
    on_date: date,
    template: Path,
    target: Path,
) -> dict[str, Any]:
    """Пишет диагностику и книгу отчёта.

    Выполняется в отдельном процессе: возвращает тайминги, статистику и
    готовые сообщения диагностики — их в лог пишет сервис.
    """
    start = time.perf_counter()
    dfs, fallbacks = prepare_tests(dfs)
    diagnostics = write_diagnostics(
        path=target.parent,
        on_date=on_date,
        dfs=dfs,
        fallbacks=fallbacks,
    )
    df = prepare_dataframe(dfs)
    prepare = time.perf_counter() - start
    stats: dict[str, int] = {
        "rows_stock": len(df),
        # счётчики по заполненным ячейкам отчёта: J, O, AC, M/N
        "rows_previous": int(df["prev_resp"].notna().sum()),
        "rows_current": int(df["current_resp"].notna().sum()),
        "rows_failed": int(df["failed_resp_owc"].notna().sum()),
        "rows_previous_state": int(df["state_type"].notna().sum()),
    }
    timings: dict[str, float] = {
        "time_prepare": round(prepare, 1),
        **_fill_workbook(df, template, target),
    }
    return {"timings": timings, "stats": stats, "diagnostics": diagnostics}
