from app.core.services import init_mapper
from app.infrastructure.db.dao import local
from app.infrastructure.provider import DbProvider


async def init_mappers(provider: DbProvider) -> None:
    async with provider.local_session() as session:
        field_dao = local.FieldReplaceDAO(session)
        reservoir_dao = local.ReservoirReplaceDAO(session)
        layer_dao = local.LayerReplaceDAO(session)
        gtm_dao = local.GtmReplaceDAO(session)
        await init_mapper.init_field_mapper(field_dao)
        await init_mapper.init_reservoir_mapper(reservoir_dao)
        await init_mapper.init_multi_reservoir_mapper(reservoir_dao)
        await init_mapper.init_multi_split_reservoir_mapper(reservoir_dao)
        await init_mapper.init_layer_mapper(layer_dao)
        await init_mapper.init_multi_layer_mapper(layer_dao)
        await init_mapper.init_gtm_mapper(gtm_dao)
