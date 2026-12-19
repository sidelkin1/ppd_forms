from dataclasses import dataclass
from datetime import date
from pathlib import Path
from shutil import make_archive

import pandas as pd

from app.core.models.dto import TaskOilLoss
from app.core.utils.process_pool import ProcessPoolManager
from app.core.utils.save_dataframe import save_to_excel
from app.infrastructure.db.dao.sql.reporters.oil_loss import (
    FirstRateOilLossReporter,
    MaxRateOilLossReporter,
)


def _calc_loss(df: pd.DataFrame) -> pd.DataFrame:
    df["start_oilcut"] = df["start_oil_rate"] / df["start_liq_rate"]
    df["end_oilcut"] = df["end_oil_rate"] / df["end_liq_rate"]
    df["start_oilcut"] = df["start_oilcut"].fillna(df["end_oilcut"].fillna(0))
    df["end_oilcut"] = df["end_oilcut"].fillna(df["start_oilcut"].fillna(0))
    df["dW"] = df["end_inj_rate"] - df["start_inj_rate"]
    df["dQoil"] = df["end_oil_rate"] - df["start_oil_rate"]
    df["dQoil(dQliq)"] = (
        0.5
        * (df["start_oilcut"] + df["end_oilcut"])
        * (df["end_liq_rate"] - df["start_liq_rate"])
    )
    df["dQoil(dWcut)"] = (
        0.5
        * (df["end_liq_rate"] + df["start_liq_rate"])
        * (df["end_oilcut"] - df["start_oilcut"])
    )
    df.drop(columns=["start_oilcut", "end_oilcut"], inplace=True)
    return df


def _process_data(df: pd.DataFrame, date_to: date) -> pd.DataFrame:
    df["end_dat_rep"] = df["end_dat_rep"].fillna(date_to)
    cols = ["end_oil_rate", "end_liq_rate", "end_watercut", "end_inj_rate"]
    df[cols] = df[cols].fillna(0)
    df = _calc_loss(df)
    return df


@dataclass(frozen=True, slots=True)
class OilLossDeps:
    dao: FirstRateOilLossReporter | MaxRateOilLossReporter
    pool: ProcessPoolManager


async def oil_loss_report(
    task: TaskOilLoss, path: Path, deps: OilLossDeps
) -> None:
    df = await deps.dao.read_one(
        date_from=task.date_from, date_to=task.date_to
    )
    df = await deps.pool.run(_process_data, df, task.date_to)
    await save_to_excel(df, path / "oil_loss.xlsx")
    make_archive(str(path), "zip", root_dir=path)
