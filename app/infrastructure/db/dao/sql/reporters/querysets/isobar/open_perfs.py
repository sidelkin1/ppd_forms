"""Обычные открытые перфорации на дату отчёта для сводной «Изобары».

Выборка исключает типы НЛД: такие стволы идут отдельной веткой с
синтетическим состоянием ``НЛД`` и не должны одновременно попадать в
``открыт. перф.``.
"""

from sqlalchemy import bindparam, func, or_, select
from sqlalchemy.orm import aliased
from sqlalchemy.sql.selectable import Subquery

from app.infrastructure.db.models.ofm.codes import DictG
from app.infrastructure.db.models.ofm.udmurtneft_n import (
    WellHdr,
    WellPerforations,
)

from .common import base_reservoir_id
from .nld_perfs import NLD_COMP_TYPES


def select_open_wellbores() -> Subquery:
    """Стволы с открытой на дату отчёта перфорацией, кроме НЛД.

    Берутся все такие тройки «скважина, базовый объект, ствол»: часть из
    них уже есть в фонде (тогда даёт историю), остальные добавятся со
    состоянием «открыт. перф.» — в фонде ОФМ их почему-то нет, хотя
    перфорация открыта. Интервалы с типом НЛД исключены: у них своя
    ветка и синтетическое состояние ``НЛД``.

    Активность проверяется как ``comp_date <= on_date AND
    close_date >= on_date``. Ветка ``close_date IS NULL`` оставлена как
    обратная совместимость: по текущим данным OFM пустых ``close_date``
    нет (открытые интервалы закодированы сентинельной датой
    ``3000-01-03``).
    """
    branch = aliased(WellHdr)
    return (
        select(
            func.coalesce(branch.parent_uwi, branch.uwi).label("uwi"),
            base_reservoir_id().label("reservoir_id"),
            branch.uwi.label("bs_uwi"),
            WellPerforations.layer_id.label("raw_reservoir_id"),
        )
        .select_from(WellPerforations)
        .join(branch, branch.uwi == WellPerforations.uwi)
        .join(DictG, DictG.id == WellPerforations.layer_id)
        .where(
            WellPerforations.comp_date <= bindparam("on_date"),
            WellPerforations.close_date.is_(None)
            | (WellPerforations.close_date >= bindparam("on_date")),
            # `NOT IN` вернул бы NULL для пустого comp_type и молча выкинул
            # такой интервал из выборки — сохраняем поведение без фильтра.
            or_(
                WellPerforations.comp_type.is_(None),
                WellPerforations.comp_type.not_in(NLD_COMP_TYPES),
            ),
        )
        .distinct()
        .subquery("open_wellbores")
    )
