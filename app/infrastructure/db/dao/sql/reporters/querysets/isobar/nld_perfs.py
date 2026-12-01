"""Открытые НЛД-перфорации (нелицензионный дострел) для сводной «Изобары»."""

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import aliased
from sqlalchemy.sql.selectable import Subquery

from app.infrastructure.db.models.ofm.codes import DictG
from app.infrastructure.db.models.ofm.udmurtneft_n import (
    WellHdr,
    WellPerforations,
)

from .common import base_reservoir_id

# Коды типа перфорации НЛД (нелицензионный дострел). Общие для НЛД-выборки
# и для исключения НЛД из обычных открытых перфораций.
NLD_COMP_TYPES = ("643461", "643481", "643501", "643301")


def _select_nld_events() -> Subquery:
    """События перфорации с первой датой НЛД по каждому интервалу.

    Первой датой НЛД считается минимальная ``comp_date`` среди событий с
    кодом НЛД, у которых ``close_date - comp_date = 1``: такая пара дат
    кодирует сам факт дострела. Оконный ``min`` считается по всем событиям
    интервала ``uwi/layer_id/top/base``, поэтому дата доступна каждой
    строке, а не только агрегату.
    """
    interval = (
        WellPerforations.uwi,
        WellPerforations.layer_id,
        WellPerforations.top,
        WellPerforations.base,
    )
    first_nld_date = func.min(
        case(
            (
                and_(
                    WellPerforations.comp_type.in_(NLD_COMP_TYPES),
                    WellPerforations.close_date - WellPerforations.comp_date
                    == 1,
                ),
                WellPerforations.comp_date,
            )
        )
    ).over(partition_by=interval)
    return select(
        WellPerforations.uwi.label("uwi"),
        WellPerforations.layer_id.label("layer_id"),
        WellPerforations.top.label("top"),
        WellPerforations.base.label("base"),
        WellPerforations.comp_date.label("comp_date"),
        WellPerforations.close_date.label("close_date"),
        WellPerforations.comp_type.label("comp_type"),
        WellPerforations.rec_id.label("rec_id"),
        first_nld_date.label("first_nld_date"),
    ).subquery("nld_events")


def _select_open_nld_intervals() -> Subquery:
    """Интервалы, у которых последнее событие — НЛД.

    События берутся начиная с первой даты НЛД интервала. Последним
    считается событие с наибольшими ``close_date``, ``comp_date`` и
    ``rec_id`` — той же сортировкой, что ``KEEP (DENSE_RANK LAST ORDER BY
    CLOSE_DATE, COMP_DATE, REC_ID)`` в контрольном SQL. Интервал остаётся
    в выборке, только если код этого последнего события — НЛД.
    """
    events = _select_nld_events()
    ranked = (
        select(
            events.c.uwi,
            events.c.layer_id,
            events.c.comp_type,
            func.row_number()
            .over(
                partition_by=(
                    events.c.uwi,
                    events.c.layer_id,
                    events.c.top,
                    events.c.base,
                ),
                order_by=(
                    events.c.close_date.desc(),
                    events.c.comp_date.desc(),
                    events.c.rec_id.desc(),
                ),
            )
            .label("rn"),
        )
        .where(
            events.c.first_nld_date.is_not(None),
            events.c.comp_date >= events.c.first_nld_date,
        )
        .subquery("nld_ranked")
    )
    return (
        select(ranked.c.uwi, ranked.c.layer_id)
        .where(
            ranked.c.rn == 1,
            ranked.c.comp_type.in_(NLD_COMP_TYPES),
        )
        .subquery("nld_intervals")
    )


def select_nld_wellbores() -> Subquery:
    """Стволы с открытым НЛД-интервалом, приведённые к ключам фонда.

    Фильтра по ``on_date`` или ``stock_date`` нет: актуальность НЛД
    определяется типом последнего события интервала, а не датой отчёта.
    После соединения с ``WellHdr`` и ``DictG`` получаются те же ключи
    ``uwi``, ``reservoir_id``, ``raw_reservoir_id``, ``bs_uwi``, что и у
    обычной выборки открытых перфораций; ``distinct`` убирает дубли от
    нескольких интервалов одного объекта.
    """
    intervals = _select_open_nld_intervals()
    branch = aliased(WellHdr)
    return (
        select(
            func.coalesce(branch.parent_uwi, branch.uwi).label("uwi"),
            base_reservoir_id().label("reservoir_id"),
            branch.uwi.label("bs_uwi"),
            intervals.c.layer_id.label("raw_reservoir_id"),
        )
        .select_from(intervals)
        .join(branch, branch.uwi == intervals.c.uwi)
        .join(DictG, DictG.id == intervals.c.layer_id)
        .distinct()
        .subquery("nld_wellbores")
    )
