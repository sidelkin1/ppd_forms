from datetime import date

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.db.dao.sql.reporters.local import LocalBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import (
    select_profile_report,
)


class WellProfileReporter(LocalBaseDAO):
    def __init__(self, pool: async_sessionmaker[AsyncSession]) -> None:
        super().__init__(pool)
        self._profile = select_profile_report()

    async def read_profile(
        self, *, date_from: date, date_to: date
    ) -> pd.DataFrame:
        return await self._perform_query(
            self._profile, {"date_from": date_from, "date_to": date_to}
        )
