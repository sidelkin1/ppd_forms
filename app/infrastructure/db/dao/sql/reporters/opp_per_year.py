from datetime import date

import pandas as pd
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.db.dao.sql.reporters.ofm import OfmBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import (
    select_well_profiles,
)


class OppPerYearReporter(OfmBaseDAO):
    def __init__(self, pool: sessionmaker[Session]) -> None:
        super().__init__(pool)
        self._profiles = select_well_profiles()

    async def read_profiles(
        self, *, date_from: date, date_to: date
    ) -> pd.DataFrame:
        return await self._perform_query(
            self._profiles, {"date_from": date_from, "date_to": date_to}
        )
