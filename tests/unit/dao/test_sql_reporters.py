import ast
import threading
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from sqlalchemy import bindparam, column, literal, select, table
from sqlalchemy.sql.expression import Select

from app.infrastructure.db.dao.sql.ofm.base import BaseDAO as OfmOrmBaseDAO
from tests.mocks.sql_reporters import (
    RecordingOfmExecuteSessionMock,
    RecordingOfmPoolMock,
    StubOfmReporterMock,
)

_INFRA_DIR = Path(__file__).resolve().parents[3] / "app" / "infrastructure"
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


def test_infrastructure_has_no_web_framework_imports() -> None:
    violations: list[str] = []
    for path in sorted(_INFRA_DIR.rglob("*.py")):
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
                    rel = path.relative_to(_INFRA_DIR.parent)
                    violations.append(f"{rel}:{node.lineno} imports {root}")
    assert violations == []
