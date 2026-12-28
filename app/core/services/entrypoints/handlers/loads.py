from typing import Any

from app.core.models.dto import DatabaseResponse, ExcelResponse, UtilsResponse
from app.core.models.enums import ExcelTableName, LoadMode, UtilsTableName
from app.core.services.entrypoints.context import get_context
from app.core.services.entrypoints.registry import WorkRegistry
from app.infrastructure.db.dao.complex.loaders import BaseLoader
from app.infrastructure.db.dao.complex.loaders.ofm_loader import OfmLoader

_EXCEL_ROUTES = tuple(
    f"excel:{table.value}:{mode.value}"
    for table in ExcelTableName
    for mode in LoadMode
)

_DATABASE_ROUTES = (
    "database:report:refresh",
    "database:report:reload",
    "database:profile:refresh",
)

_UTILS_ROUTES = tuple(
    f"utils:{table.value}:{mode.value}"
    for table in UtilsTableName
    for mode in LoadMode
)


async def _run_loader(loader: BaseLoader[Any, Any], mode: LoadMode) -> None:
    match mode:
        case LoadMode.refresh:
            await loader.refresh()
        case LoadMode.reload:
            await loader.reload()


async def _run_ofm_loader(
    loader: OfmLoader[Any, Any], response: DatabaseResponse
) -> None:
    params = {
        "date_from": response.task.date_from,
        "date_to": response.task.date_to,
    }
    match response.task.mode:
        case LoadMode.refresh:
            await loader.refresh(**params)
        case LoadMode.reload:
            await loader.reload(**params)


async def load_excel(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    file = wc.upload(response.job, response.task.file)
    mappers = await wc.load_mappers()
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).excel(
            response.task.table, file, wc.app_config.delimiter, mappers
        )
        await _run_loader(loader, response.task.mode)


async def load_database(
    response: DatabaseResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    with wc.provider.ofm_session() as ofm_session:
        mappers = await wc.load_mappers()
        async with wc.provider.local_session() as local_session:
            loader = wc.loaders(local_session).ofm(
                response.task.table, ofm_session, mappers
            )
            await _run_ofm_loader(loader, response)


async def load_replace(response: UtilsResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    file = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).replace(
            response.task.table, file, wc.app_config.delimiter
        )
        await _run_loader(loader, response.task.mode)


def register(registry: WorkRegistry) -> None:
    registry.add_many(_EXCEL_ROUTES)(load_excel)
    registry.add_many(_DATABASE_ROUTES)(load_database)
    registry.add_many(_UTILS_ROUTES)(load_replace)
