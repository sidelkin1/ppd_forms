from collections.abc import Sequence

import pandas as pd
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.expression import CompoundSelect, Select

from app.infrastructure.db.dao.sql.reporters.ofm import OfmBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import fnv

PORO_COLUMNS = (
    "uwi",
    "layer_name",
    "cid",
    "xcoord",
    "ycoord",
    "ktop",
    "kbot",
    "poro",
    "knas",
    "h",
)
EVENT_COLUMNS = (
    "uwi",
    "date_op",
    "type_action",
    "top",
    "base",
    "prof",
)
MONTHLY_INJ_COLUMNS = (
    "uwi",
    "dat_rep",
    "water",
)
_GROUP_SIZE = 900  # лимит списка IN в Oracle — 1000 выражений


def _groups(uwis: Sequence[str]) -> list[list[str]]:
    keys = sorted({u for u in uwis if pd.notna(u)})
    return [
        keys[start : start + _GROUP_SIZE]
        for start in range(0, len(keys), _GROUP_SIZE)
    ]


def _map_alt_action(value: object) -> str:
    if not isinstance(value, str):
        return ""
    if "заливка" in value.lower():
        return "SQUEEZE"
    if value == "GDI":
        return "GDI"
    return "PERFORATION"


class FnvReporter(OfmBaseDAO):
    def __init__(self, pool: sessionmaker[Session]) -> None:
        super().__init__(pool)
        self._cumwat = fnv.select_cumwat()
        self._layers = fnv.select_layers()
        self._poro = fnv.select_poro()
        self._poro_alt = fnv.select_poro_alt()
        self._events = fnv.select_events()
        self._events_alt = fnv.select_events_alt()
        self._monthly_inj = fnv.select_monthly_inj()

    async def _query_by_uwis(
        self,
        queryset: Select | CompoundSelect,
        uwis: Sequence[str],
        columns: tuple[str, ...],
    ) -> pd.DataFrame:
        groups = _groups(uwis)
        if not groups:
            return pd.DataFrame(columns=list(columns))
        frames = [
            await self._perform_query(queryset, {"uwis": group})
            for group in groups
        ]
        if len(frames) == 1:
            return frames[0]
        return pd.concat(frames, ignore_index=True)

    async def cumwat(self, field_id: int) -> pd.DataFrame:
        return await self._perform_query(self._cumwat, {"field_id": field_id})

    async def layers(self, field_id: int) -> pd.DataFrame:
        return await self._perform_query(self._layers, {"field_id": field_id})

    async def poro(
        self, alternative: bool, uwis: Sequence[str]
    ) -> pd.DataFrame:
        queryset = self._poro_alt if alternative else self._poro
        return await self._query_by_uwis(queryset, uwis, PORO_COLUMNS)

    async def events(
        self, alternative: bool, uwis: Sequence[str]
    ) -> pd.DataFrame:
        if alternative:
            events = await self._query_by_uwis(
                self._events_alt, uwis, EVENT_COLUMNS
            )
            if not events.empty:
                events["type_action"] = events["type_action"].map(
                    _map_alt_action
                )
            return events
        return await self._query_by_uwis(self._events, uwis, EVENT_COLUMNS)

    async def monthly_inj(self, uwis: Sequence[str]) -> pd.DataFrame:
        return await self._query_by_uwis(
            self._monthly_inj, uwis, MONTHLY_INJ_COLUMNS
        )
