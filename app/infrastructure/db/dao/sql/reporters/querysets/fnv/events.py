from sqlalchemy import (
    CompoundSelect,
    Select,
    bindparam,
    desc,
    literal_column,
    select,
    union_all,
)

from app.infrastructure.db.models.ofm.udmurtneft_n import (
    GeophysSt,
    GeophysStAbsorp,
)
from app.infrastructure.db.models.ofm.unofm import HeaderId, Perf, PerfAlt


def _select_perf() -> Select:
    return select(
        Perf.uwi,
        Perf.date_op,
        Perf.type_action,
        Perf.top,
        Perf.base,
        literal_column("0").label("prof"),
    ).where(Perf.uwi.in_(bindparam("uwis", expanding=True)))


def _select_perf_alt() -> Select:
    return select(
        PerfAlt.uwi,
        PerfAlt.date_op,
        PerfAlt.type_action,
        PerfAlt.top,
        PerfAlt.base,
        literal_column("0").label("prof"),
    ).where(
        PerfAlt.uwi.in_(bindparam("uwis", expanding=True)),
        PerfAlt.type_action.is_not(None),
    )


def _select_geophys() -> Select:
    return (
        select(
            HeaderId.uwi,
            GeophysSt.rec_date.label("date_op"),
            literal_column("'GDI'").label("type_action"),
            GeophysStAbsorp.top,
            GeophysStAbsorp.bottom.label("base"),
            GeophysStAbsorp.diff_absorp.label("prof"),
        )
        .join(GeophysSt, GeophysSt.id == GeophysStAbsorp.id)
        .join(HeaderId, HeaderId.uwi == GeophysSt.uwi)
        .where(
            HeaderId.uwi.in_(bindparam("uwis", expanding=True)),
            GeophysStAbsorp.diff_absorp.is_not(None),
        )
        .distinct()
    )


def select_events() -> CompoundSelect:
    return union_all(_select_perf(), _select_geophys()).order_by(
        "uwi", "date_op", desc("type_action")
    )


def select_events_alt() -> CompoundSelect:
    return union_all(_select_perf_alt(), _select_geophys()).order_by(
        "uwi", "date_op", desc("type_action")
    )
