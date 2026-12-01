from sqlalchemy import bindparam, func, or_, select
from sqlalchemy.sql.expression import ScalarSelect, Select

from app.infrastructure.db.models.ofm.udmurtneft_n import (
    WellHdr,
    WellPerforations,
)

from .reservoirs import select_reservoir_ids


def _select_well_uwi() -> Select:
    return select(WellHdr.uwi).where(
        WellHdr.well_name == bindparam("well"),
        WellHdr.field == bindparam("field_id"),
    )


def _select_well_uwi_with_open_perf() -> ScalarSelect:
    # Ветка close_date IS NULL оставлена как обратная совместимость:
    # по текущим данным OFM пустых close_date нет (открытые интервалы
    # закодированы сентинельной датой 3000-01-03).
    subq = _select_well_uwi().subquery()
    return (
        select(func.max(WellPerforations.uwi).label("uwi"))
        .where(
            WellPerforations.uwi.like(func.concat(subq.c.uwi, "%")),
            WellPerforations.comp_date <= bindparam("on_date"),
            or_(
                WellPerforations.close_date.is_(None),
                WellPerforations.close_date >= bindparam("on_date"),
            ),
            WellPerforations.layer_id.in_(select_reservoir_ids()),
        )
        .scalar_subquery()
    )


def select_well_branch() -> Select:
    subq1 = _select_well_uwi().scalar_subquery()
    subq2 = _select_well_uwi_with_open_perf()
    return select(func.coalesce(subq2, subq1).label("uwi"))


def select_well_base_uwi() -> Select:
    """Базовый UWI скважины: стволы сводятся к родительскому.

    МЭР и техрежим хранят историю по базовой скважине без суффикса
    ствола (``B1``/``B2``), поэтому фильтр идёт по
    ``coalesce(WellHdr.parent_uwi, WellHdr.uwi)``.
    """
    return select(func.coalesce(WellHdr.parent_uwi, WellHdr.uwi)).where(
        WellHdr.well_name == bindparam("well"),
        WellHdr.field == bindparam("field_id"),
    )
