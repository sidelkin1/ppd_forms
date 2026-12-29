from collections.abc import Sequence
from datetime import date

import pandas as pd
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.db.dao.sql.reporters.ofm import OfmBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import well_test

PERF_COLUMNS = (
    "field",
    "well",
    "reservoir",
    "branch",
    "comp_date",
    "close_date",
)


class OfmWellTestReporter(OfmBaseDAO):
    def __init__(self, pool: sessionmaker[Session]) -> None:
        super().__init__(pool)
        self._branches = well_test.select_well_branch()
        self._perfs = well_test.select_well_perfs()
        self._neighbs = well_test.select_ofm_neighbs()
        self._pvt = well_test.select_pvt_props()

    async def read_branches(
        self,
        *,
        fields: Sequence[str],
        well: str,
        cids: Sequence[str],
        end_date: date,
    ) -> pd.DataFrame:
        return await self._perform_query(
            self._branches,
            {
                "fields": list(fields),
                "well": well,
                "cids": list(cids),
                "end_date": end_date,
            },
        )

    async def read_perfs(
        self,
        *,
        fields: Sequence[str],
        wells: Sequence[str],
        cids: Sequence[str],
        history_start: date,
    ) -> pd.DataFrame:
        return await self._perform_query(
            self._perfs,
            {
                "fields": list(fields),
                "wells": list(wells),
                "cids": list(cids),
                "history_start": history_start,
            },
        )

    async def read_neighbs(
        self,
        *,
        field: str,
        well: str,
        reservoirs: Sequence[str],
        radius: float,
    ) -> pd.DataFrame:
        return await self._perform_query(
            self._neighbs,
            {
                "field": field,
                "well": well,
                "reservoirs": list(reservoirs),
                "radius": radius,
            },
        )

    async def read_pvt(
        self,
        *,
        field: str,
        well: str,
        reservoirs: Sequence[str],
    ) -> pd.DataFrame:
        return await self._perform_query(
            self._pvt,
            {
                "field": field,
                "well": well,
                "reservoirs": list(reservoirs),
            },
        )
