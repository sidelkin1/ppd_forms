"""Открытые НЛД-перфорации (нелицензионный дострел) для сводной «Изобары»."""

from sqlalchemy import and_, func, or_, select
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


def _select_open_nld_intervals() -> Subquery:
    """Интервалы, у которых последнее событие — НЛД.

    Исходными считаются события НЛД с ``close_date - comp_date = 1``:
    такая пара дат кодирует сам факт дострела. Последующие события того
    же объекта и ствола ищутся через полное вхождение исходного
    интервала: ``top <= wp.top AND base >= wp.base`` и
    ``comp_date >= wp.close_date``. К ним же добавлено само исходное
    событие по совпадению ``rec_id``.

    Последним считается событие с наибольшими ``close_date``,
    ``comp_date`` и ``rec_id`` — той же сортировкой, что ``KEEP
    (DENSE_RANK LAST ORDER BY WP2.CLOSE_DATE, WP2.COMP_DATE,
    WP2.REC_ID)`` в контрольном SQL. Интервал остаётся в выборке, только
    если код этого последнего события — НЛД.
    """
    wp = aliased(WellPerforations)
    wp2 = aliased(WellPerforations)
    joined = (
        select(
            wp.uwi.label("uwi"),
            wp.layer_id.label("layer_id"),
            wp.top.label("top"),
            wp.base.label("base"),
            wp2.comp_type.label("comp_type"),
            wp2.close_date.label("close_date"),
            wp2.comp_date.label("comp_date"),
            wp2.rec_id.label("rec_id"),
        )
        .select_from(wp)
        .outerjoin(
            wp2,
            or_(
                wp2.rec_id == wp.rec_id,
                and_(
                    wp2.uwi == wp.uwi,
                    wp2.layer_id == wp.layer_id,
                    wp2.top <= wp.top,
                    wp2.base >= wp.base,
                    wp2.comp_date >= wp.close_date,
                ),
            ),
        )
        .where(
            wp.comp_type.in_(NLD_COMP_TYPES),
            wp.close_date - wp.comp_date == 1,
        )
        .subquery("nld_joined")
    )
    ranked = select(
        joined.c.uwi,
        joined.c.layer_id,
        joined.c.comp_type,
        func.row_number()
        .over(
            partition_by=(
                joined.c.uwi,
                joined.c.layer_id,
                joined.c.top,
                joined.c.base,
            ),
            order_by=(
                joined.c.close_date.desc(),
                joined.c.comp_date.desc(),
                joined.c.rec_id.desc(),
            ),
        )
        .label("rn"),
    ).subquery("nld_ranked")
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
