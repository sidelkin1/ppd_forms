from datetime import date

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.sql.expression import CompoundSelect, Select

from app.infrastructure.db.dao.sql.reporters.local import LocalBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import oil_loss


class OilLossReporter(LocalBaseDAO):
    def __init__(
        self,
        pool: async_sessionmaker[AsyncSession],
        *,
        mer_queryset: Select | CompoundSelect,
    ) -> None:
        super().__init__(pool)
        self._mer = mer_queryset

    async def read_mer(
        self, *, date_from: date, date_to: date
    ) -> pd.DataFrame:
        return await self._perform_query(
            self._mer, {"date_from": date_from, "date_to": date_to}
        )


class FirstRateOilLossReporter(OilLossReporter):
    def __init__(self, pool: async_sessionmaker[AsyncSession]) -> None:
        super().__init__(
            pool, mer_queryset=oil_loss.select_monthly_report_for_first_rate()
        )


class MaxRateOilLossReporter(OilLossReporter):
    def __init__(self, pool: async_sessionmaker[AsyncSession]) -> None:
        super().__init__(
            pool, mer_queryset=oil_loss.select_monthly_report_for_max_rate()
        )
