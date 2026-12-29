from pathlib import Path
from shutil import make_archive

from app.core.models.dto import TaskCompensation
from app.core.utils.save_dataframe import save_to_excel
from app.infrastructure.db.dao.sql.reporters import CompensationReporter


async def compensation_report(
    task: TaskCompensation, path: Path, dao: CompensationReporter
) -> None:
    df = await dao.read_rates(on_date=task.on_date)
    df["oil_fvf"] = df["oil_fvf"].fillna("")
    await save_to_excel(df, path / "compensation.xlsx")
    make_archive(str(path), "zip", root_dir=path)
