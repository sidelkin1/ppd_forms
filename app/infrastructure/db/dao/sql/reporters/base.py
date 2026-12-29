import asyncio
from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any, Generic, TypeVar

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.expression import CompoundSelect, Select

Pool = TypeVar(
    "Pool",
    bound=sessionmaker[Session] | async_sessionmaker[AsyncSession],
    covariant=True,
    contravariant=False,
)


class BaseDAO(ABC, Generic[Pool]):
    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    @abstractmethod
    async def _perform_query(
        self,
        queryset: Select | CompoundSelect,
        params: Mapping[str, Any] | None = None,
    ) -> pd.DataFrame:
        raise NotImplementedError

    async def _query_all(
        self,
        queries: Mapping[
            str,
            tuple[Select | CompoundSelect, Mapping[str, Any] | None],
        ],
    ) -> dict[str, pd.DataFrame]:
        async with asyncio.TaskGroup() as tg:
            tasks = {
                key: tg.create_task(self._perform_query(stmt, params))
                for key, (stmt, params) in queries.items()
            }
        return {key: task.result() for key, task in tasks.items()}
