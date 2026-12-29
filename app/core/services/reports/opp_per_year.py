from dataclasses import dataclass
from pathlib import Path
from shutil import make_archive

import pandas as pd

from app.core.models.dto import TaskOppPerYear
from app.core.utils.process_pool import ProcessPoolManager
from app.core.utils.save_dataframe import save_to_excel
from app.infrastructure.db.dao.sql.reporters import OppPerYearReporter


@dataclass(frozen=True, slots=True)
class OppPerYearDeps:
    dao: OppPerYearReporter
    pool: ProcessPoolManager


def _get_per_well(df: pd.DataFrame) -> pd.DataFrame:
    per_well = df.drop_duplicates().copy()
    per_well["rec_date"] = per_well["rec_date"].dt.date
    return per_well


def _get_per_year(df: pd.DataFrame) -> pd.DataFrame:
    grouper = [
        pd.Grouper(key="field"),
        pd.Grouper(key="reservoir"),
        pd.Grouper(key="well_type"),
        pd.Grouper(freq="YS", key="rec_date"),
    ]
    per_year = df.groupby(grouper, as_index=False).agg(["size", "nunique"])
    per_year["rec_date"] = per_year["rec_date"].dt.date
    # Избавляемся от мультииндекса
    per_year.columns = per_year.columns.values  # type: ignore[assignment]
    return per_year


def _process_data(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    df["reservoir"] = df["reservoir"].str.split(" ")
    df = df.explode("reservoir")
    per_well = _get_per_well(df)
    per_year = _get_per_year(df)
    return per_well, per_year


async def opp_per_year_report(
    task: TaskOppPerYear, path: Path, deps: OppPerYearDeps
) -> None:
    df = await deps.dao.read_profiles(
        date_from=task.date_from, date_to=task.date_to
    )
    per_well, per_year = await deps.pool.run(_process_data, df)
    await save_to_excel(per_well, path / "opp_per_well.xlsx")
    await save_to_excel(per_year, path / "opp_per_year.xlsx")
    make_archive(str(path), "zip", root_dir=path)
