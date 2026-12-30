from sqlalchemy import Select, bindparam, func, select

from app.infrastructure.db.models.ofm.unofm import MonthlyInj


def select_monthly_inj() -> Select:
    return (
        select(
            MonthlyInj.uwi,
            MonthlyInj.dat_rep,
            func.sum(MonthlyInj.water).label("water"),
        )
        .where(MonthlyInj.uwi.in_(bindparam("uwis", expanding=True)))
        .group_by(MonthlyInj.uwi, MonthlyInj.dat_rep)
        .order_by(MonthlyInj.uwi, MonthlyInj.dat_rep)
    )
