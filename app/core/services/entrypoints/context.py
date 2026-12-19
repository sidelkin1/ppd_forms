from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from app.common.paths import PathProvider
from app.core.config.models.app import AppSettings
from app.core.models.dto.jobs.job_stamp import JobStamp
from app.core.utils.process_pool import ProcessPoolManager
from app.infrastructure.files.config.models.csv import CsvSettings
from app.infrastructure.holder import HolderDAO
from app.infrastructure.provider import DbProvider

_CTX_KEY = "worker"

DaoFactory = Callable[..., AbstractAsyncContextManager[HolderDAO]]


def _require_value(value: str | None, name: str) -> str:
    if not value:
        raise ValueError(f"Job field '{name}' is required")
    return value


@dataclass(frozen=True, slots=True)
class WorkerContext:
    app_config: AppSettings
    csv_config: CsvSettings
    paths: PathProvider
    pool: ProcessPoolManager
    provider: DbProvider
    local_dao: DaoFactory
    ofm_dao: DaoFactory
    ofm_local_dao: DaoFactory
    ofm_redis_dao: DaoFactory

    @property
    def data_dir(self) -> Path:
        return self.paths.data_dir

    def result_dir(self, job: JobStamp) -> Path:
        user_id = _require_value(job.user_id, "user_id")
        file_id = _require_value(job.file_id, "file_id")
        return self.paths.dir_path(user_id, file_id)

    def upload(self, job: JobStamp, file: str) -> Path:
        user_id = _require_value(job.user_id, "user_id")
        return self.paths.upload_dir(user_id) / file

    def upload_dir(self, job: JobStamp) -> Path:
        user_id = _require_value(job.user_id, "user_id")
        return self.paths.upload_dir(user_id)


def get_context(ctx: dict[str, Any]) -> WorkerContext:
    return cast(WorkerContext, ctx[_CTX_KEY])


def find_context(ctx: dict[str, Any]) -> WorkerContext | None:
    return cast(WorkerContext | None, ctx.get(_CTX_KEY))


def set_context(ctx: dict[str, Any], value: WorkerContext) -> None:
    ctx[_CTX_KEY] = value
