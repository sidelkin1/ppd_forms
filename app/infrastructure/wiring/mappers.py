from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.dao import local
from app.infrastructure.db.mappers import ReplaceMappers


async def load_mappers(
    session: AsyncSession, delimiter: str
) -> ReplaceMappers:
    """Читает 4 таблицы замен из Postgres и собирает ReplaceMappers."""
    field_rows = await local.FieldReplaceDAO(session).get_grouped_patterns()
    reservoir_rows = await local.ReservoirReplaceDAO(
        session
    ).get_grouped_patterns()
    layer_rows = await local.LayerReplaceDAO(session).get_all()
    gtm_rows = await local.GtmReplaceDAO(session).get_all()
    return ReplaceMappers.build(
        field_rows=field_rows,
        reservoir_rows=reservoir_rows,
        layer_rows=layer_rows,
        gtm_rows=gtm_rows,
        delimiter=delimiter,
    )
