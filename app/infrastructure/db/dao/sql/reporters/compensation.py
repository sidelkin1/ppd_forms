from datetime import date

import pandas as pd
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.db.dao.sql.reporters.ofm import OfmBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import (
    select_compensation_rates,
)


class CompensationReporter(OfmBaseDAO):
    def __init__(self, pool: sessionmaker[Session]) -> None:
        super().__init__(pool)
        self._rates = select_compensation_rates()

    async def read_rates(self, *, on_date: date) -> pd.DataFrame:
        return await self._perform_query(self._rates, {"on_date": on_date})
