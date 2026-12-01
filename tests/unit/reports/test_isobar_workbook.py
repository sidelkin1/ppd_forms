"""Тесты приведения текста ячеек шаблона «Изобары»."""

from openpyxl.cell.rich_text import CellRichText

from app.core.services.reports.isobar.workbook import _cell_text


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
