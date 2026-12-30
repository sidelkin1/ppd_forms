import threading
from collections.abc import Mapping
from types import TracebackType
from typing import Any, Self

import pandas as pd
from sqlalchemy import Engine, create_engine, event, literal, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.expression import CompoundSelect, Select

from app.infrastructure.db.dao.sql.reporters.fnv import FnvReporter
from app.infrastructure.db.dao.sql.reporters.ofm import OfmBaseDAO


class RecordingOfmSessionMock:
    """Обёртка над ``Session``, фиксирующая поток на каждом шаге."""

    def __init__(
        self,
        session: Session,
        events: list[tuple[str, int]],
        *,
        connection_error: Exception | None = None,
    ) -> None:
        self._session = session
        self._events = events
        self._connection_error = connection_error

    def __enter__(self) -> Self:
        self._events.append(("enter", threading.get_ident()))
        self._session.__enter__()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._events.append(("exit", threading.get_ident()))
        self._session.__exit__(exc_type, exc, tb)

    def connection(self) -> Any:
        self._events.append(("connection", threading.get_ident()))
        if self._connection_error is not None:
            raise self._connection_error
        return self._session.connection()


class RecordingOfmPoolMock:
    """Пул сессий на in-memory SQLite, пишущий ``thread_id`` на каждом шаге."""

    def __init__(
        self,
        events: list[tuple[str, int]],
        *,
        connection_error: Exception | None = None,
    ) -> None:
        self._events = events
        self._connection_error = connection_error
        self.engine: Engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
        )
        event.listen(
            self.engine, "before_cursor_execute", self._on_cursor_execute
        )
        self._factory = sessionmaker(self.engine)

    def _on_cursor_execute(
        self,
        conn: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        del conn, cursor, statement, parameters, context, executemany
        self._events.append(("sql_execute", threading.get_ident()))

    def __call__(self) -> RecordingOfmSessionMock:
        self._events.append(("pool_call", threading.get_ident()))
        return RecordingOfmSessionMock(
            self._factory(),
            self._events,
            connection_error=self._connection_error,
        )

    def dispose(self) -> None:
        self.engine.dispose()


class RecordingResultMock:
    """Результат ``Session.execute``, фиксирующий поток при вызове ``all``."""

    def __init__(
        self, events: list[tuple[str, int]], rows: list[dict[str, Any]]
    ) -> None:
        self._events = events
        self._rows = rows

    def all(self) -> list[dict[str, Any]]:
        self._events.append(("result_all", threading.get_ident()))
        return list(self._rows)


class RecordingOfmExecuteSessionMock:
    """Сессия ``sql.ofm.BaseDAO``, пишущая поток ``execute`` и ``all``."""

    def __init__(
        self, events: list[tuple[str, int]], rows: list[dict[str, Any]]
    ) -> None:
        self._events = events
        self._rows = rows
        self.executed: list[
            tuple[Select | CompoundSelect, dict[str, Any]]
        ] = []

    def execute(
        self, queryset: Select | CompoundSelect, params: dict[str, Any]
    ) -> RecordingResultMock:
        self._events.append(("execute", threading.get_ident()))
        self.executed.append((queryset, dict(params)))
        return RecordingResultMock(self._events, self._rows)


class StubOfmReporterMock(OfmBaseDAO):
    """Минимальный наследник ``OfmBaseDAO`` для проверки ``_perform_query``."""

    async def run(
        self,
        queryset: Select | CompoundSelect,
        params: Mapping[str, Any] | None = None,
    ) -> pd.DataFrame:
        return await self._perform_query(queryset, params)

    async def run_all(
        self,
        queries: Mapping[
            str,
            tuple[Select | CompoundSelect, Mapping[str, Any] | None],
        ],
    ) -> dict[str, pd.DataFrame]:
        return await self._query_all(queries)


class StubFnvReporterMock(FnvReporter):
    """Заглушка ``FnvReporter`` с записью чанков ``uwis`` без БД."""

    def __init__(self, response: pd.DataFrame | None = None) -> None:
        self._poro = select(literal(1))
        self._poro_alt = select(literal(2))
        self._events = select(literal(3))
        self._events_alt = select(literal(4))
        self._monthly_inj = select(literal(5))
        self._response = response
        self.calls: list[tuple[Select | CompoundSelect, list[str]]] = []

    async def _perform_query(
        self,
        queryset: Select | CompoundSelect,
        params: Mapping[str, Any] | None = None,
    ) -> pd.DataFrame:
        uwis = list(params["uwis"]) if params and "uwis" in params else []
        self.calls.append((queryset, uwis))
        if self._response is not None:
            return self._response.copy()
        return pd.DataFrame({"uwi": uwis})
