from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession

from app.common.paths import PathProvider
from app.core.config.models.app import AppSettings
from app.core.models.dto.jobs.job_stamp import JobStamp
from app.core.utils.process_pool import ProcessPoolManager
from app.infrastructure.db.mappers import ReplaceMappers
from app.infrastructure.files.config.models.csv import CsvSettings
from app.infrastructure.provider import DbProvider
from app.infrastructure.wiring import (
    LoaderFactory,
    ReporterFactory,
    SourceFactory,
    load_mappers,
)

_CTX_KEY = "worker"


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
    sources: SourceFactory
    reporters: ReporterFactory

    @property
    def data_dir(self) -> Path:
        return self.paths.data_dir

    def loaders(self, session: AsyncSession) -> LoaderFactory:
        return LoaderFactory(session, self.sources)

    async def load_mappers(self) -> ReplaceMappers:
        async with self.provider.local_session() as session:
            return await load_mappers(session, self.app_config.delimiter)

    def result_dir(self, job: JobStamp) -> Path:
        user_id = _require_value(job.user_id, "user_id")
        return self.paths.dir_path(user_id, job.file_id)

    def upload(self, job: JobStamp, file: str) -> Path:
        return self.upload_dir(job) / file

    def upload_dir(self, job: JobStamp) -> Path:
        user_id = _require_value(job.user_id, "user_id")
        return self.paths.upload_dir(user_id)


def get_context(ctx: dict[str, Any]) -> WorkerContext:
    return cast(WorkerContext, ctx[_CTX_KEY])


def find_context(ctx: dict[str, Any]) -> WorkerContext | None:
    return cast(WorkerContext | None, ctx.get(_CTX_KEY))


def set_context(ctx: dict[str, Any], value: WorkerContext) -> None:
    ctx[_CTX_KEY] = value
