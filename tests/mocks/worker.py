from contextlib import asynccontextmanager, contextmanager
from typing import Any

from app.core.services.entrypoints.context import WorkerContext
from app.infrastructure.db.mappers import ReplaceMappers
from app.infrastructure.provider import DbProvider
from tests.mocks.factories import LoaderFactoryMock


class DbProviderMock(DbProvider):
    """Провайдер БД, отдающий заглушки сессий без реальных пулов."""

    @asynccontextmanager
    async def local_session(self):
        yield object()

    @contextmanager
    def ofm_session(self):
        yield object()


class WorkerContextMock(WorkerContext):
    """Контекст воркера с подменяемыми загрузчиками и снимком мапперов."""

    def __init__(
        self,
        base: WorkerContext,
        *,
        fake_loaders: LoaderFactoryMock | None = None,
        mappers: ReplaceMappers | None = None,
    ) -> None:
        super().__init__(
            app_config=base.app_config,
            csv_config=base.csv_config,
            paths=base.paths,
            pool=base.pool,
            provider=base.provider,
            sources=base.sources,
            reporters=base.reporters,
        )
        object.__setattr__(self, "_fake_loaders", fake_loaders)
        object.__setattr__(
            self, "_stub_mappers", mappers or ReplaceMappers.empty()
        )
        object.__setattr__(self, "_load_mappers_calls", 0)

    def loaders(self, session: Any) -> Any:
        fake = object.__getattribute__(self, "_fake_loaders")
        if fake is not None:
            return fake
        return super().loaders(session)

    async def load_mappers(self) -> ReplaceMappers:
        calls = object.__getattribute__(self, "_load_mappers_calls")
        object.__setattr__(self, "_load_mappers_calls", calls + 1)
        return object.__getattribute__(self, "_stub_mappers")

    @property
    def load_mappers_calls(self) -> int:
        return object.__getattribute__(self, "_load_mappers_calls")
