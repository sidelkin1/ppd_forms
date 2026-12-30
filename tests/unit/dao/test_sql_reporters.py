import ast
import threading
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
import pytest
from pydantic import BaseModel
from sqlalchemy import bindparam, column, literal, select, table
from sqlalchemy.sql.expression import Select

from app.common.config.models.paths import Paths
from app.infrastructure.db.dao.sql.ofm.base import BaseDAO as OfmOrmBaseDAO
from app.infrastructure.db.dao.sql.reporters.fnv import (
    _GROUP_SIZE,
    EVENT_COLUMNS,
    MONTHLY_INJ_COLUMNS,
    PORO_COLUMNS,
)
from tests.mocks.sql_reporters import (
    RecordingOfmExecuteSessionMock,
    RecordingOfmPoolMock,
    StubFnvReporterMock,
    StubOfmReporterMock,
)

_FORBIDDEN_WEB_ROOTS = frozenset({"fastapi", "starlette"})


class _ItemModel(BaseModel):
    id: int
    name: str


@pytest.mark.asyncio
async def test_ofm_base_dao_runs_entire_sync_block_in_worker_thread() -> None:
    events: list[tuple[str, int]] = []
    pool = RecordingOfmPoolMock(events)
    reporter = StubOfmReporterMock(pool)  # type: ignore[arg-type]
    loop_thread = threading.get_ident()
    stmt: Select[Any] = select(bindparam("field_id").label("value"))

    try:
        df = await reporter.run(stmt, {"field_id": 42})
    finally:
        pool.dispose()

    assert df["value"].item() == 42
    assert [name for name, _ in events] == [
        "pool_call",
        "enter",
        "connection",
        "sql_execute",
        "exit",
    ]
    thread_ids = {tid for _, tid in events}
    assert len(thread_ids) == 1
    assert loop_thread not in thread_ids


@pytest.mark.asyncio
async def test_ofm_base_dao_closes_session_on_connection_error() -> None:
    events: list[tuple[str, int]] = []
    pool = RecordingOfmPoolMock(
        events, connection_error=RuntimeError("oracle connection failed")
    )
    reporter = StubOfmReporterMock(pool)  # type: ignore[arg-type]
    loop_thread = threading.get_ident()

    try:
        with pytest.raises(RuntimeError, match="oracle connection failed"):
            await reporter.run(select(literal(1)))
    finally:
        pool.dispose()

    assert [name for name, _ in events] == [
        "pool_call",
        "enter",
        "connection",
        "exit",
    ]
    assert all(tid != loop_thread for _, tid in events)


@pytest.mark.asyncio
async def test_ofm_base_dao_closes_session_on_sql_error() -> None:
    events: list[tuple[str, int]] = []
    pool = RecordingOfmPoolMock(events)
    reporter = StubOfmReporterMock(pool)  # type: ignore[arg-type]
    loop_thread = threading.get_ident()
    broken_stmt: Select[Any] = select(column("x")).select_from(
        table("missing_table")
    )

    try:
        with pytest.raises(Exception, match="missing_table"):
            await reporter.run(broken_stmt)
    finally:
        pool.dispose()

    assert [name for name, _ in events] == [
        "pool_call",
        "enter",
        "connection",
        "sql_execute",
        "exit",
    ]
    assert all(tid != loop_thread for _, tid in events)


@pytest.mark.asyncio
async def test_base_dao_query_all_runs_keyed_queries() -> None:
    events: list[tuple[str, int]] = []
    pool = RecordingOfmPoolMock(events)
    reporter = StubOfmReporterMock(pool)  # type: ignore[arg-type]
    stmt_a: Select[Any] = select(bindparam("a").label("val"))
    stmt_b: Select[Any] = select(literal("ok").label("val"))

    try:
        dfs = await reporter.run_all(
            {"first": (stmt_a, {"a": 10}), "second": (stmt_b, None)}
        )
    finally:
        pool.dispose()

    assert set(dfs) == {"first", "second"}
    assert dfs["first"]["val"].item() == 10
    assert dfs["second"]["val"].item() == "ok"


@pytest.mark.asyncio
async def test_ofm_orm_base_dao_runs_execute_and_fetch_in_worker_thread() -> (
    None
):
    events: list[tuple[str, int]] = []
    session = RecordingOfmExecuteSessionMock(
        events, [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}]
    )
    dao = OfmOrmBaseDAO(
        _ItemModel,
        select(literal(1)),
        session,  # type: ignore[arg-type]
    )
    loop_thread = threading.get_ident()

    items = await dao.get_by_params(field_id=7)

    assert items == [_ItemModel(id=1, name="A"), _ItemModel(id=2, name="B")]
    assert [name for name, _ in events] == ["execute", "result_all"]
    assert session.executed[0][1] == {"field_id": 7}
    thread_ids = {tid for _, tid in events}
    assert len(thread_ids) == 1
    assert loop_thread not in thread_ids


def test_infrastructure_has_no_web_framework_imports(paths: Paths) -> None:
    infra_dir = paths.base_dir / "app" / "infrastructure"
    violations: list[str] = []
    for path in sorted(infra_dir.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots = [node.module.split(".")[0]]
            else:
                continue
            for root in roots:
                if root in _FORBIDDEN_WEB_ROOTS:
                    rel = path.relative_to(infra_dir.parent)
                    violations.append(f"{rel}:{node.lineno} imports {root}")
    assert violations == []


@pytest.mark.asyncio
async def test_fnv_reporter_empty_uwis_skips_database() -> None:
    reporter = StubFnvReporterMock()

    poro = await reporter.poro(False, [])
    events = await reporter.events(False, [])
    events_alt = await reporter.events(True, [])
    inj = await reporter.monthly_inj([])

    assert reporter.calls == []
    assert list(poro.columns) == list(PORO_COLUMNS)
    assert list(events.columns) == list(EVENT_COLUMNS)
    assert list(events_alt.columns) == list(EVENT_COLUMNS)
    assert list(inj.columns) == list(MONTHLY_INJ_COLUMNS)


@pytest.mark.asyncio
async def test_fnv_reporter_chunks_uwis_under_oracle_in_limit() -> None:
    reporter = StubFnvReporterMock()
    uwis = [f"W{i:04d}" for i in range(_GROUP_SIZE * 2 + 5)]
    # Add duplicates to verify deduplication before chunking.
    df = await reporter.monthly_inj([*uwis, "W0000", "W0001"])

    assert [len(batch) for _, batch in reporter.calls] == [
        _GROUP_SIZE,
        _GROUP_SIZE,
        5,
    ]
    assert len(df) == _GROUP_SIZE * 2 + 5


@pytest.mark.asyncio
async def test_fnv_reporter_filters_null_uwis_before_sorting() -> None:
    reporter = StubFnvReporterMock()
    uwis: list[Any] = [None, "W2", np.nan, "W1", "W2"]

    df = await reporter.monthly_inj(uwis)
    assert len(reporter.calls) == 1
    assert reporter.calls[0][1] == ["W1", "W2"]
    assert len(df) == 2

    only_null = await reporter.monthly_inj([None, np.nan])  # type: ignore[list-item]
    assert len(reporter.calls) == 1
    assert only_null.empty
    assert list(only_null.columns) == list(MONTHLY_INJ_COLUMNS)


@pytest.mark.asyncio
async def test_fnv_reporter_routes_poro_and_events_by_alternative() -> None:
    raw = pd.DataFrame(
        {
            "uwi": ["W1", "W1", "W1", "W1", "W1"],
            "date_op": [
                datetime(2020, 1, 1),
                datetime(2020, 1, 2),
                datetime(2020, 1, 3),
                datetime(2020, 1, 4),
                datetime(2020, 1, 5),
            ],
            "type_action": [
                "Заливка цементом",
                "GDI",
                "Перфорация",
                None,
                np.nan,
            ],
            "top": [100.0] * 5,
            "base": [105.0] * 5,
            "prof": [0, 50, 0, 0, 0],
        }
    )
    reporter = StubFnvReporterMock(response=raw)

    result_alt = await reporter.events(True, ["W1"])
    assert result_alt["type_action"].tolist() == [
        "SQUEEZE",
        "GDI",
        "PERFORATION",
        "",
        "",
    ]
    assert reporter.calls[0][0] is reporter._events_alt

    official_raw = pd.DataFrame(
        {
            "uwi": ["W1", "W1"],
            "date_op": [datetime(2020, 1, 1), datetime(2020, 1, 2)],
            "type_action": ["SQUEEZE", "PERFORATION"],
            "top": [100.0, 100.0],
            "base": [105.0, 105.0],
            "prof": [0, 0],
        }
    )
    official_reporter = StubFnvReporterMock(response=official_raw)
    result_official = await official_reporter.events(False, ["W1"])
    assert result_official["type_action"].tolist() == [
        "SQUEEZE",
        "PERFORATION",
    ]
    assert official_reporter.calls[0][0] is official_reporter._events

    poro_reporter = StubFnvReporterMock()
    await poro_reporter.poro(False, ["W1"])
    await poro_reporter.poro(True, ["W1"])
    assert poro_reporter.calls[0][0] is poro_reporter._poro
    assert poro_reporter.calls[1][0] is poro_reporter._poro_alt

    empty_reporter = StubFnvReporterMock(
        response=pd.DataFrame(columns=list(EVENT_COLUMNS))
    )
    empty_result = await empty_reporter.events(True, ["W1"])
    assert empty_result.empty
