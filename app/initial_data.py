import asyncio
import logging

from app.common.config.models.paths import Paths
from app.core.models.enums import InitTable
from app.core.services.entrypoints import db, mapper
from app.infrastructure.db.config.main import get_postgres_settings
from app.infrastructure.db.factories.local import create_pool
from app.infrastructure.provider import DbProvider
from app.infrastructure.wiring import SourceFactory

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_REPLACE_TABLES = (
    InitTable.field_replace,
    InitTable.reservoir_replace,
    InitTable.layer_replace,
    InitTable.gtm_replace,
)

_MAIN_TABLES = (
    InitTable.well_profile,
    InitTable.well_test,
)

_ALL_TABLES = (
    InitTable.monthly_report,
    InitTable.well_profile,
    InitTable.well_test,
    InitTable.inj_well_database,
    InitTable.neighborhood,
    InitTable.new_strategy_inj,
    InitTable.new_strategy_oil,
)


async def _initialize_tables(
    provider: DbProvider, paths: Paths, tables: tuple[InitTable, ...]
) -> None:
    sources = SourceFactory()
    async with asyncio.TaskGroup() as tg:
        for table in tables:
            file = getattr(paths, table.value)
            tg.create_task(db.init_table(provider, sources, table, file))


async def initialize_replace(provider: DbProvider, paths: Paths) -> None:
    await _initialize_tables(provider, paths, _REPLACE_TABLES)


async def initialize_mapper(provider: DbProvider) -> None:
    await mapper.init_mappers(provider)


async def initialize_main(provider: DbProvider, paths: Paths) -> None:
    await _initialize_tables(provider, paths, _MAIN_TABLES)


async def initialize_all(provider: DbProvider, paths: Paths) -> None:
    await _initialize_tables(provider, paths, _ALL_TABLES)


async def main() -> None:  # pragma: no cover
    provider: DbProvider | None = None
    try:
        logger.info("Создание исходных данных")
        postgres_config = get_postgres_settings()
        pool = create_pool(postgres_config)
        provider = DbProvider(local_pool=pool)
        paths = Paths()
        await initialize_replace(provider, paths)
        await initialize_mapper(provider)
        await initialize_main(provider, paths)
        logger.info("Исходные данные созданы")
    finally:
        if provider is not None:
            await provider.dispose()


if __name__ == "__main__":
    asyncio.run(main())
