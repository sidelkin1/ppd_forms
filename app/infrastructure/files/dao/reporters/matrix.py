from datetime import date
from pathlib import Path

import pandas as pd
from fastapi.concurrency import run_in_threadpool

from app.infrastructure.db.mappers import ReplaceMappers


class MatrixReporter:
    usecols = [
        "М-е",
        "№ скв.",
        "Объект",
        "Дата",
        "ГТМ",
        "Округа",
        "Проблемность",
        "Описание ГТМ",
    ]
    columns = [
        "field",
        "well",
        "reservoir",
        "gtm_date",
        "gtm_group",
        "neighbs",
        "gtm_problem",
        "gtm_description",
    ]
    dropna_columns = [
        "field",
        "well",
        "reservoir",
        "gtm_date",
        "gtm_group",
        "neighbs",
    ]
    fillna_columns = [
        "gtm_problem",
        "gtm_description",
    ]

    def __init__(
        self, path: Path, wells: str | None, mappers: ReplaceMappers
    ) -> None:
        self.wells = path / wells if wells else None
        self.converters = {
            "М-е": lambda s: mappers.field[str(s)],
            "№ скв.": lambda s: mappers.well_no_branch[str(s)],
            "Объект": lambda s: mappers.reservoir[str(s)],
            "Округа": lambda s: mappers.multi_well_no_branch[str(s)],
            "Дата": lambda s: pd.to_datetime(s, format="%d.%m.%Y").date(),
        }

    def _load_wells(
        self, date_from: date, date_to: date
    ) -> pd.DataFrame | None:
        if self.wells is None:
            return None
        df = pd.read_excel(  # type: ignore[call-overload]
            self.wells,
            converters=self.converters,
            usecols=self.usecols,
            engine="calamine",
        )
        df.columns = self.columns  # type: ignore[assignment]
        df = (
            df.dropna(subset=self.dropna_columns)
            .assign(reservoir_neighbs=None)
            .loc[df["gtm_date"].between(date_from, date_to)]
        )
        df[self.fillna_columns] = df[self.fillna_columns].fillna("")
        return df

    async def get_wells(
        self, *, date_from: date, date_to: date
    ) -> pd.DataFrame | None:
        df = await run_in_threadpool(self._load_wells, date_from, date_to)
        return df
