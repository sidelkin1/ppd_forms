import pandas as pd

from app.core.services.reports.isobar.columns import (
    AGGREGATE_NO_CURRENT,
    AGGREGATE_NO_PERF,
    AGGREGATE_NO_PERF_COLOR,
    SYNTHETIC_STATUS_COLORS,
)
from app.core.services.reports.isobar.preparation import _fill_aggregates

GREEN = AGGREGATE_NO_PERF_COLOR
RED = SYNTHETIC_STATUS_COLORS["НЛД"]
BLUE = SYNTHETIC_STATUS_COLORS["открыт. перф."]
GRAY = SYNTHETIC_STATUS_COLORS["стар. ствол"]


def _row(
    *,
    field: str = "F1",
    well_name: str = "W1",
    parent: str | None = None,
    cid: str = "R1",
    status: str = "раб.",
    has_open_perf: object = 1,
) -> dict[str, object]:
    return {
        "field": field,
        "well_name": well_name,
        "parent": parent if parent is not None else well_name,
        "cid": cid,
        "status": status,
        "has_open_perf": has_open_perf,
    }


def _aggregates(
    rows: list[dict[str, object]],
) -> list[tuple[tuple[str, str], ...]]:
    df = _fill_aggregates(pd.DataFrame(rows))
    return df["aggregates"].tolist()


def test_current_fund_with_open_perf_has_no_aggregates() -> None:
    assert _aggregates([_row(has_open_perf=1)]) == [()]


def test_current_fund_without_open_perf() -> None:
    expected = ((f"[{AGGREGATE_NO_PERF}]", GREEN),)
    assert _aggregates([_row(has_open_perf=0)]) == [expected]
    assert _aggregates([_row(has_open_perf=None)]) == [expected]
    assert _aggregates([_row(has_open_perf=float("nan"))]) == [expected]


def test_current_fund_lists_nld_on_other_objects() -> None:
    rows = [
        _row(has_open_perf=1),
        _row(cid="R1", status="НЛД"),
        _row(cid="Бш10", status="НЛД"),
        _row(cid="Бш2", status="НЛД"),
        _row(cid="Вр", status="НЛД"),
        _row(cid="Вр", status="НЛД"),
    ]
    assert _aggregates(rows)[0] == (("[НЛД - Бш2, Бш10, Вр]", RED),)


def test_current_fund_lists_open_perf_on_other_objects() -> None:
    rows = [
        _row(has_open_perf=1),
        _row(cid="Тур", status="открыт. перф."),
        _row(cid="Бш", status="открыт. перф."),
    ]
    assert _aggregates(rows)[0] == (("[открыт. перф. - Бш, Тур]", BLUE),)


def test_current_fund_combines_all_aggregates_in_order() -> None:
    rows = [
        _row(has_open_perf=0),
        _row(cid="Тур", status="открыт. перф."),
        _row(cid="Бш", status="НЛД"),
        _row(cid="Вр", status="НЛД"),
    ]
    assert _aggregates(rows)[0] == (
        (
            f"[{AGGREGATE_NO_PERF}]",
            GREEN,
        ),
        ("[НЛД - Бш, Вр]", RED),
        ("[открыт. перф. - Тур]", BLUE),
    )


def test_aggregates_are_isolated_by_well() -> None:
    rows = [
        _row(well_name="303", cid="R1", has_open_perf=1),
        _row(well_name="303", cid="Тур", status="НЛД"),
        _row(well_name="303", cid="Бш", status="открыт. перф."),
        _row(well_name="303B1", cid="R1", has_open_perf=1),
        _row(well_name="303B1", cid="Вр", status="НЛД"),
    ]
    aggregates = _aggregates(rows)
    assert aggregates[0] == (
        ("[НЛД - Тур]", RED),
        ("[открыт. перф. - Бш]", BLUE),
    )
    # Строка 303B1 не получает агрегаты от ствола 303 и наоборот.
    assert aggregates[3] == (("[НЛД - Вр]", RED),)


def test_aggregates_are_isolated_by_field() -> None:
    rows = [
        _row(field="F1", cid="R1", has_open_perf=1),
        _row(field="F1", cid="Бш", status="НЛД"),
        _row(field="F2", cid="R1", has_open_perf=1),
        _row(field="F2", cid="Вр", status="НЛД"),
    ]
    aggregates = _aggregates(rows)
    assert aggregates[0] == (("[НЛД - Бш]", RED),)
    assert aggregates[2] == (("[НЛД - Вр]", RED),)


def test_old_wellbore_with_current_wellbore_has_no_aggregates() -> None:
    rows = [
        _row(well_name="W1B1", parent="W1", cid="R1", status="стар. ствол"),
        _row(well_name="W1", parent="W1", cid="R1", status="раб."),
    ]
    assert _aggregates(rows)[0] == ()


def test_old_wellbore_without_current_wellbore() -> None:
    rows = [
        _row(
            well_name="W1B1",
            parent="W1",
            cid="R1",
            status="стар. ствол",
            has_open_perf=0,
        ),
        # Текущий ствол есть, но на другом объекте — не считается.
        _row(well_name="W1", parent="W1", cid="R2", status="раб."),
    ]
    assert _aggregates(rows)[0] == ((f"[{AGGREGATE_NO_CURRENT}]", GRAY),)


def test_old_wellbore_without_current_wellbore_is_isolated_by_parent() -> None:
    rows = [
        _row(
            well_name="W1B1",
            parent="W1",
            cid="R1",
            status="стар. ствол",
        ),
        # Текущий ствол есть на том же объекте, но у другой родительской
        # скважины — не считается текущим стволом для прежнего ствола.
        _row(well_name="W2", parent="W2", cid="R1", status="раб."),
    ]
    assert _aggregates(rows)[0] == ((f"[{AGGREGATE_NO_CURRENT}]", GRAY),)


def test_synthetic_rows_have_empty_aggregates() -> None:
    rows = [
        _row(cid="R1", status="НЛД", has_open_perf=0),
        _row(cid="R1", status="открыт. перф.", has_open_perf=0),
    ]
    assert _aggregates(rows) == [(), ()]
