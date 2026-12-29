import asyncio
from collections.abc import Mapping
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.expression import CompoundSelect, Select

from app.infrastructure.db.dao.sql.reporters.base import BaseDAO


class OfmBaseDAO(BaseDAO[sessionmaker[Session]]):
    async def _perform_query(
        self,
        queryset: Select | CompoundSelect,
        params: Mapping[str, Any] | None = None,
    ) -> pd.DataFrame:
        query_params = dict(params) if params else None

        def pandas_query() -> pd.DataFrame:
            with self.pool() as session:
                return pd.read_sql_query(
                    queryset,
                    session.connection(),
                    params=query_params,
                )

        return await asyncio.to_thread(pandas_query)
