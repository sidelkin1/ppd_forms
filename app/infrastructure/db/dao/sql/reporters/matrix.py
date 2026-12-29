from datetime import date

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.db.dao.sql.reporters.local import LocalBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import matrix


class MatrixReporter(LocalBaseDAO):
    def __init__(self, pool: async_sessionmaker[AsyncSession]) -> None:
        super().__init__(pool)
        self._ns_ppd = matrix.select_new_strategy_inj()
        self._ns_oil = matrix.select_new_strategy_oil()
        self._mer = matrix.select_monthly_report()

    async def read_all(
        self,
        *,
        date_from: date,
        date_to: date,
        mer_date_from: date,
        mer_date_to: date,
    ) -> dict[str, pd.DataFrame]:
        dates = {"date_from": date_from, "date_to": date_to}
        mer_dates = {
            "mer_date_from": mer_date_from,
            "mer_date_to": mer_date_to,
        }
        return await self._query_all(
            {
                "ns_ppd": (self._ns_ppd, dates),
                "ns_oil": (self._ns_oil, dates),
                "mer": (self._mer, mer_dates),
            }
        )
