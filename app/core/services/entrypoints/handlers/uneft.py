from typing import Any

from app.core.models.dto import (
    FieldsResponse,
    ReservoirsResponse,
    UneftFieldDB,
    UneftReservoirDB,
    UneftWellDB,
    WellsResponse,
)
from app.core.services.entrypoints.context import get_context
from app.core.services.entrypoints.registry import WorkRegistry
from app.core.services.uneft import uneft_fields, uneft_reservoirs, uneft_wells


async def get_fields(
    response: FieldsResponse, ctx: dict[str, Any]
) -> UneftFieldDB | list[UneftFieldDB] | None:
    wc = get_context(ctx)
    with wc.provider.ofm_session() as ofm_session:
        async with wc.provider.redis() as redis:
            dao = wc.sources.uneft(
                ofm_session, redis, wc.app_config.keep_result
            )
            return await uneft_fields(
                response.task.stock, response.task.field_id, dao
            )


async def get_reservoirs(
    response: ReservoirsResponse, ctx: dict[str, Any]
) -> list[UneftReservoirDB]:
    wc = get_context(ctx)
    with wc.provider.ofm_session() as ofm_session:
        async with wc.provider.redis() as redis:
            dao = wc.sources.uneft(
                ofm_session, redis, wc.app_config.keep_result
            )
            return await uneft_reservoirs(response.task.field_id, dao)


async def get_wells(
    response: WellsResponse, ctx: dict[str, Any]
) -> list[UneftWellDB]:
    wc = get_context(ctx)
    with wc.provider.ofm_session() as ofm_session:
        async with wc.provider.redis() as redis:
            dao = wc.sources.uneft(
                ofm_session, redis, wc.app_config.keep_result
            )
            return await uneft_wells(
                response.task.stock, response.task.field_id, dao
            )


def register(registry: WorkRegistry) -> None:
    registry.add("uneft:fields")(get_fields)
    registry.add("uneft:reservoirs")(get_reservoirs)
    registry.add("uneft:wells")(get_wells)
