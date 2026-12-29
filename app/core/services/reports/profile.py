from dataclasses import dataclass
from pathlib import Path
from shutil import make_archive

import pandas as pd

from app.core.models.dto import TaskProfile
from app.core.utils.process_pool import ProcessPoolManager
from app.core.utils.save_dataframe import save_to_excel
from app.infrastructure.db.dao.sql.reporters import WellProfileReporter


@dataclass(frozen=True, slots=True)
class ProfileDeps:
    dao: WellProfileReporter
    pool: ProcessPoolManager
    delimiter: str


def _group_diff_absorb(df: pd.DataFrame) -> pd.DataFrame:
    columns = df.columns.difference(["diff_absorp", "remarks"], sort=False)
    df["diff_absorp"] /= df.groupby(level=0)["diff_absorp"].transform(len)
    return df.groupby(columns.to_list(), as_index=False).agg(
        {
            "diff_absorp": lambda s: s.sum(min_count=1),
            "remarks": (
                lambda s: (
                    s[s.str.contains(r"\w+", na=False)]
                    .drop_duplicates()
                    .str.cat(sep=",")
                )
            ),
        }
    )


def _calc_layer_rate(df: pd.DataFrame, rate: str) -> pd.DataFrame:
    df[f"{rate}_layer"] = df[f"{rate}_all"] * df["diff_absorp"] / 100
    df[f"{rate}_layer"] = df[f"{rate}_layer"].fillna(df[rate])
    df[rate] = df[rate].mul(df["1/num_layer"], fill_value=1)
    return df


def _calc_layer_rates(df: pd.DataFrame) -> pd.DataFrame:
    columns = ["field", "well_name", "cid_all", "cid", "rec_date"]
    df["1/num_layer"] = 1 / df.groupby(columns)["layer"].transform(len)
    df = _calc_layer_rate(df, "liq_rate")
    df = _calc_layer_rate(df, "inj_rate")
    return df


def _process_data(df: pd.DataFrame, delimiter: str) -> pd.DataFrame:
    df["layer"] = df["layer"].str.split(delimiter)
    df = df.explode("layer")
    df["rec_date"] = df["rec_date"].fillna("")
    df["well_type"] = df["well_type"].fillna("")
    df["layer"] = df["layer"].fillna("")
    df = _group_diff_absorb(df)
    df.loc[
        df["rec_date"].notna()
        & df["rec_date"].ne("")
        & df["diff_absorp"].isna(),
        "diff_absorp",
    ] = 0
    df = _calc_layer_rates(df)
    return df


async def profile_report(
    task: TaskProfile, path: Path, deps: ProfileDeps
) -> None:
    df = await deps.dao.read_profile(
        date_from=task.date_from, date_to=task.date_to
    )
    df = await deps.pool.run(_process_data, df, deps.delimiter)
    await save_to_excel(df, path / "profile.xlsx")
    make_archive(str(path), "zip", root_dir=path)
