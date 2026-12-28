from pathlib import Path

from app.core.models.enums import InitTable
from app.core.services import init_db
from app.infrastructure.db.mappers import ReplaceMappers
from app.infrastructure.provider import DbProvider
from app.infrastructure.wiring import LoaderFactory, SourceFactory


async def init_replace_table(
    provider: DbProvider,
    sources: SourceFactory,
    table: InitTable,
    file: Path,
) -> None:
    async with provider.local_session() as session:
        initializer = LoaderFactory(session, sources).replace_initializer(
            table, file
        )
        await init_db.initialize(initializer)


async def init_data_table(
    provider: DbProvider,
    sources: SourceFactory,
    table: InitTable,
    file: Path,
    mappers: ReplaceMappers,
) -> None:
    async with provider.local_session() as session:
        initializer = LoaderFactory(session, sources).data_initializer(
            table, file, mappers
        )
        await init_db.initialize(initializer)
