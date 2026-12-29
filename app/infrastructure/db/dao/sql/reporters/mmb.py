from collections.abc import Sequence

import pandas as pd
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.expression import Select

from app.infrastructure.db.dao.sql.reporters.ofm import OfmBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import mmb


class MmbReporter(OfmBaseDAO):
    def __init__(
        self,
        pool: sessionmaker[Session],
        *,
        rates_queryset: Select | None = None,
    ) -> None:
        super().__init__(pool)
        self._rates = (
            mmb.select_tank_rates()
            if rates_queryset is None
            else rates_queryset
        )
        self._resp = mmb.select_tank_pressures()
        self._bhp = mmb.select_tank_bhp()
        self._works = mmb.select_tank_works()

    async def read_all(
        self, *, uids: Sequence[str]
    ) -> dict[str, pd.DataFrame]:
        params = {"uids": list(uids)}
        return await self._query_all(
            {
                "rates": (self._rates, params),
                "resp": (self._resp, params),
                "bhp": (self._bhp, params),
                "works": (self._works, params),
            }
        )


class MmbAltReporter(MmbReporter):
    def __init__(self, pool: sessionmaker[Session]) -> None:
        super().__init__(
            pool, rates_queryset=mmb.select_tank_alternative_rates()
        )
