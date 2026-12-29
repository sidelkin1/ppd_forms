from collections.abc import Sequence
from datetime import date

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.db.dao.sql.reporters.local import LocalBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import well_test


class LocalWellTestReporter(LocalBaseDAO):
    def __init__(self, pool: async_sessionmaker[AsyncSession]) -> None:
        super().__init__(pool)
        self._gdis = well_test.select_well_tests()
        self._gtm = well_test.select_new_strategy()
        self._neighbs = well_test.select_neighb_tests()

    async def read_gtms(
        self,
        *,
        field: str,
        well: str,
        date_from: date,
        date_to: date,
    ) -> pd.DataFrame:
        return await self._perform_query(
            self._gtm,
            {
                "field": field,
                "well": well,
                "date_from": date_from,
                "date_to": date_to,
            },
        )

    async def read_tests(
        self,
        *,
        field: str,
        well: str,
        reservoirs: Sequence[str],
        report_date: date,
    ) -> pd.DataFrame:
        return await self._perform_query(
            self._gdis,
            {
                "field": field,
                "well": well,
                "reservoirs": list(reservoirs),
                "report_date": report_date,
            },
        )

    async def read_neighb_tests(
        self,
        *,
        uids: Sequence[str],
        date_from: date,
        report_date: date,
    ) -> pd.DataFrame:
        return await self._perform_query(
            self._neighbs,
            {
                "uids": list(uids),
                "date_from": date_from,
                "report_date": report_date,
            },
        )
