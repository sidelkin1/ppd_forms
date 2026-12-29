import pandas as pd
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.db.dao.sql.reporters.ofm import OfmBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import fnv


class FnvReporter(OfmBaseDAO):
    def __init__(self, pool: sessionmaker[Session]) -> None:
        super().__init__(pool)
        self._cumwat = fnv.select_cumwat()
        self._layers = fnv.select_layers()
        self._poro = fnv.select_poro()
        self._poro_alt = fnv.select_poro_alt()
        self._events = fnv.select_events()
        self._events_alt = fnv.select_events_alt()
        self._totwat = fnv.select_totwat()

    async def cumwat(self, field_id: int) -> pd.DataFrame:
        return await self._perform_query(self._cumwat, {"field_id": field_id})

    async def layers(self, field_id: int) -> pd.DataFrame:
        return await self._perform_query(self._layers, {"field_id": field_id})

    async def poro(self, alternative: bool, uwi: str) -> pd.DataFrame:
        queryset = self._poro_alt if alternative else self._poro
        return await self._perform_query(queryset, {"uwi": uwi})

    async def events(self, alternative: bool, uwi: str) -> pd.DataFrame:
        if alternative:
            events = await self._perform_query(self._events_alt, {"uwi": uwi})
            events["type_action"] = events["type_action"].map(
                lambda x: (
                    "SQUEEZE"
                    if "заливка" in x.lower()
                    else "PERFORATION"
                    if x != "GDI"
                    else "GDI"
                )
            )
            return events
        return await self._perform_query(self._events, {"uwi": uwi})

    async def totwat(self, uwi: str, date_from: str, date_to: str) -> float:
        totwat = await self._perform_query(
            self._totwat,
            {"uwi": uwi, "date_from": date_from, "date_to": date_to},
        )
        return totwat.squeeze() or 0
