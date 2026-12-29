from collections.abc import Mapping
from typing import Any

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session
from sqlalchemy.sql.expression import CompoundSelect, Select

from app.infrastructure.db.dao.sql.reporters.base import BaseDAO


class LocalBaseDAO(BaseDAO[async_sessionmaker[AsyncSession]]):
    async def _perform_query(
        self,
        queryset: Select | CompoundSelect,
        params: Mapping[str, Any] | None = None,
    ) -> pd.DataFrame:
        query_params = dict(params) if params else None

        def pandas_query(session: Session) -> pd.DataFrame:
            return pd.read_sql_query(
                queryset, session.connection(), params=query_params
            )

        async with self.pool() as session:
            return await session.run_sync(pandas_query)
