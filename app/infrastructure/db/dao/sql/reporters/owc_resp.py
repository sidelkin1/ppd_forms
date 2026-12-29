from datetime import date

import pandas as pd
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.db.dao.sql.reporters.ofm import OfmBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import owc_resp


class OwcRespReporter(OfmBaseDAO):
    def __init__(self, pool: sessionmaker[Session]) -> None:
        super().__init__(pool)
        self._props = owc_resp.select_properties()
        self._depths = owc_resp.select_depths()

    async def read_all(
        self,
        *,
        field_id: int,
        reservoir_id: int,
        well: str,
        on_date: date,
    ) -> dict[str, pd.DataFrame]:
        params = {
            "field_id": field_id,
            "reservoir_id": reservoir_id,
            "well": well,
            "on_date": on_date,
        }
        return await self._query_all(
            {
                "props": (self._props, params),
                "depths": (self._depths, params),
            }
        )
