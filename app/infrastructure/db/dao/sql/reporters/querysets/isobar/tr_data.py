"""Давления техрежима для сводной «Изобары».

Ветка выделена из итогового запроса фонда: подзапрос склеивается с
историей только для текущих стволов, у остальных давления остаются
пустыми.
"""

from sqlalchemy import bindparam, case, func, literal, select, union_all
from sqlalchemy.sql.selectable import Subquery

from app.infrastructure.db.models.ofm.udmurtneft_n import (
    TmpWellNgOis2,
    TmpWellOpOis2,
)


def select_tmp_pressures() -> Subquery:
    """Давления техрежима, по строке на скважину и объект работы.

    ``WELLOP`` приоритетнее ``WELLNG``: ветки объединяются через
    ``UNION ALL`` с признаком источника ``src``, а ``coalesce`` выбирает
    значение ``WELLOP``. ``layer_id`` приводится к нижнему регистру и
    группируется вместе с ``uwi`` — в таком виде ключ совпадает с
    ``raw_reservoir_id`` фонда. Обе ветки фильтруются по
    ``official_date == on_date``.
    """
    wellop = select(
        TmpWellOpOis2.uwi.label("uwi"),
        func.lower(TmpWellOpOis2.layer_id).label("layer_id"),
        TmpWellOpOis2.shut_pressure.label("shut"),
        TmpWellOpOis2.flow_pressure.label("flow"),
        literal(0).label("src"),
    ).where(TmpWellOpOis2.official_date == bindparam("on_date"))
    wellng = select(
        TmpWellNgOis2.uwi.label("uwi"),
        func.lower(TmpWellNgOis2.layer_id).label("layer_id"),
        TmpWellNgOis2.layer_shut_pressure.label("shut"),
        TmpWellNgOis2.layer_flow_pressure.label("flow"),
        literal(1).label("src"),
    ).where(TmpWellNgOis2.official_date == bindparam("on_date"))
    tmp = union_all(wellop, wellng).subquery("tmp")
    # Предварительная агрегация нужна, чтобы Oracle выбрал hash join:
    # join фонда к сырым TMP-таблицам идёт ~10 с.
    return (
        select(
            tmp.c.uwi,
            tmp.c.layer_id,
            func.coalesce(
                func.max(case((tmp.c.src == 0, tmp.c.shut))),
                func.max(case((tmp.c.src == 1, tmp.c.shut))),
            ).label("p_tr"),
            func.coalesce(
                func.max(case((tmp.c.src == 0, tmp.c.flow))),
                func.max(case((tmp.c.src == 1, tmp.c.flow))),
            ).label("p_bhp"),
        )
        .group_by(tmp.c.uwi, tmp.c.layer_id)
        .subquery("tmp_pressures")
    )
