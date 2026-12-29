from datetime import date

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.sql.expression import CompoundSelect, Select

from app.infrastructure.db.dao.sql.reporters.local import LocalBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import inj_loss


class InjLossReporter(LocalBaseDAO):
    def __init__(
        self,
        pool: async_sessionmaker[AsyncSession],
        *,
        mer_queryset: Select | CompoundSelect,
    ) -> None:
        super().__init__(pool)
        self._inj_db = inj_loss.select_inj_well_database()
        self._neighbs = inj_loss.select_neighborhood()
        self._ns_ppd = inj_loss.select_new_strategy_inj()
        self._ns_oil = inj_loss.select_new_strategy_oil()
        self._mer = mer_queryset

    async def read_all(
        self, *, date_from: date, date_to: date
    ) -> dict[str, pd.DataFrame]:
        dates = {"date_from": date_from, "date_to": date_to}
        return await self._query_all(
            {
                "inj_db": (self._inj_db, None),
                "neighbs": (self._neighbs, None),
                "ns_ppd": (self._ns_ppd, None),
                "ns_oil": (self._ns_oil, dates),
                "mer": (self._mer, dates),
            }
        )


class FirstRateInjLossReporter(InjLossReporter):
    def __init__(self, pool: async_sessionmaker[AsyncSession]) -> None:
        super().__init__(
            pool, mer_queryset=inj_loss.select_monthly_report_for_first_rate()
        )


class MaxRateInjLossReporter(InjLossReporter):
    def __init__(self, pool: async_sessionmaker[AsyncSession]) -> None:
        super().__init__(
            pool, mer_queryset=inj_loss.select_monthly_report_for_max_rate()
        )
