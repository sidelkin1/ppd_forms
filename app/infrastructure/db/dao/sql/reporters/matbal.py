from collections.abc import Sequence

import pandas as pd
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.expression import Select

from app.infrastructure.db.dao.sql.reporters.ofm import OfmBaseDAO
from app.infrastructure.db.dao.sql.reporters.querysets import (
    select_field_resp,
    select_field_sum_alternative_rates,
    select_field_sum_rates,
    select_well_resp,
    select_well_sum_alternative_rates,
    select_well_sum_rates,
)


class FieldMatbalReporter(OfmBaseDAO):
    """MER rates for the whole field and its pressure measurements."""

    def __init__(
        self,
        pool: sessionmaker[Session],
        *,
        rates_queryset: Select | None = None,
    ) -> None:
        super().__init__(pool)
        self._rates = (
            select_field_sum_rates()
            if rates_queryset is None
            else rates_queryset
        )
        self._resp = select_field_resp()

    async def read_all(
        self,
        *,
        field_id: int,
        reservoirs: Sequence[str],
        reservoir_ids: Sequence[str],
    ) -> dict[str, pd.DataFrame]:
        return await self._query_all(
            {
                "rates": (
                    self._rates,
                    {"field_id": field_id, "reservoirs": list(reservoirs)},
                ),
                "resp": (
                    self._resp,
                    {
                        "field_id": field_id,
                        "reservoir_ids": list(reservoir_ids),
                    },
                ),
            }
        )


class AltFieldMatbalReporter(FieldMatbalReporter):
    """FieldMatbalReporter on the alternative MER source."""

    def __init__(self, pool: sessionmaker[Session]) -> None:
        super().__init__(
            pool, rates_queryset=select_field_sum_alternative_rates()
        )


class WellMatbalReporter(OfmBaseDAO):
    """MER rates for the given wells and their pressure measurements."""

    def __init__(
        self,
        pool: sessionmaker[Session],
        *,
        rates_queryset: Select | None = None,
    ) -> None:
        super().__init__(pool)
        self._rates = (
            select_well_sum_rates()
            if rates_queryset is None
            else rates_queryset
        )
        self._resp = select_well_resp()

    async def read_all(
        self,
        *,
        field_id: int,
        reservoirs: Sequence[str],
        reservoir_ids: Sequence[str],
        wells: Sequence[str],
    ) -> dict[str, pd.DataFrame]:
        well_list = list(wells)
        return await self._query_all(
            {
                "rates": (
                    self._rates,
                    {
                        "field_id": field_id,
                        "reservoirs": list(reservoirs),
                        "wells": well_list,
                    },
                ),
                "resp": (
                    self._resp,
                    {
                        "field_id": field_id,
                        "reservoir_ids": list(reservoir_ids),
                        "wells": well_list,
                    },
                ),
            }
        )


class AltWellMatbalReporter(WellMatbalReporter):
    """WellMatbalReporter on the alternative MER source."""

    def __init__(self, pool: sessionmaker[Session]) -> None:
        super().__init__(
            pool, rates_queryset=select_well_sum_alternative_rates()
        )
