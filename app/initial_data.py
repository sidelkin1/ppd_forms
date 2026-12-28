import asyncio
import logging

from app.common.config.models.paths import Paths
from app.core.config.main import get_app_settings
from app.core.models.enums import InitTable
from app.core.services.entrypoints import db
from app.infrastructure.db.config.main import get_postgres_settings
from app.infrastructure.db.factories.local import create_pool
from app.infrastructure.provider import DbProvider
from app.infrastructure.wiring import SourceFactory, load_mappers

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


async def _initialize_data_tables(
    provider: DbProvider,
    paths: Paths,
    tables: tuple[InitTable, ...],
    delimiter: str | None = None,
) -> None:
    sep = delimiter if delimiter is not None else get_app_settings().delimiter
    async with provider.local_session() as session:
        mappers = await load_mappers(session, sep)
    sources = SourceFactory()
    async with asyncio.TaskGroup() as tg:
        for table in tables:
            file = getattr(paths, table.value)
            tg.create_task(
                db.init_data_table(provider, sources, table, file, mappers)
            )


async def initialize_replace(provider: DbProvider, paths: Paths) -> None:
    sources = SourceFactory()
    async with asyncio.TaskGroup() as tg:
        for table in _REPLACE_TABLES:
            file = getattr(paths, table.value)
            tg.create_task(
                db.init_replace_table(provider, sources, table, file)
            )


async def initialize_main(
    provider: DbProvider, paths: Paths, delimiter: str | None = None
) -> None:
    await _initialize_data_tables(provider, paths, _MAIN_TABLES, delimiter)


async def initialize_all(
    provider: DbProvider, paths: Paths, delimiter: str | None = None
) -> None:
    await _initialize_data_tables(provider, paths, _ALL_TABLES, delimiter)


async def main() -> None:  # pragma: no cover
    provider: DbProvider | None = None
    try:
        logger.info("Создание исходных данных")
        postgres_config = get_postgres_settings()
        pool = create_pool(postgres_config)
        provider = DbProvider(local_pool=pool)
        paths = Paths()
        await initialize_replace(provider, paths)
        await initialize_main(provider, paths)
        logger.info("Исходные данные созданы")
    finally:
        if provider is not None:
            await provider.dispose()


if __name__ == "__main__":
    asyncio.run(main())
