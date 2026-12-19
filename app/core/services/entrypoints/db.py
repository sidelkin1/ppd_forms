from pathlib import Path

from app.core.models.enums import InitTable
from app.core.services import init_db
from app.infrastructure.provider import DbProvider
from app.infrastructure.wiring import LoaderFactory, SourceFactory


async def init_table(
    provider: DbProvider,
    sources: SourceFactory,
    table: InitTable,
    file: Path,
) -> None:
    async with provider.local_session() as session:
        initializer = LoaderFactory(session, sources).initializer(table, file)
        await init_db.initialize(initializer)
