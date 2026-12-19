from fastapi import APIRouter, UploadFile, status

from app.api.dependencies.auth import UserDep
from app.api.dependencies.db import SessionDep
from app.api.dependencies.job import NewJobDep
from app.api.dependencies.path import PathDep
from app.api.dependencies.redis import RedisDep
from app.api.utils.upload_file import save_upload_file
from app.core.models.dto import ExcelResponse, TaskExcel
from app.core.models.enums import ExcelTableName, LoadMode
from app.core.models.schemas import ExcelPath
from app.core.services.date_range import date_range

router = APIRouter(prefix="/excel", tags=["excel"])


@router.post("/", response_model=dict)
async def upload_file(file: UploadFile, user: UserDep, path: PathDep):
    saved = await save_upload_file(file, path.upload_dir(user.username))
    # Возвращаем фактически сохранённое имя (basename), чтобы отчёт искал
    # файл ровно там, где save_upload_file его записал.
    return {"filename": saved.name}


@router.post(
    "/{table}/{mode}",
    status_code=status.HTTP_201_CREATED,
    response_model=ExcelResponse,
    response_model_exclude_none=True,
)
async def load_database(
    table: ExcelTableName,
    mode: LoadMode,
    excel: ExcelPath,
    user: UserDep,
    redis: RedisDep,
    job: NewJobDep,
):
    task = TaskExcel(table=table, mode=mode, file=excel.file)
    response = ExcelResponse(task=task, job=job)
    await redis.enqueue_task(response, user.username)
    return response


@router.get("/{table}", response_model=dict)
async def get_dates(table: ExcelTableName, session: SessionDep, user: UserDep):
    min_date, max_date = await date_range(table, session)
    return {"min_date": min_date, "max_date": max_date}
