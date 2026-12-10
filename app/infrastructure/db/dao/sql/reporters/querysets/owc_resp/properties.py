from sqlalchemy import bindparam, func, select
from sqlalchemy.sql.expression import ScalarSelect, Select, SQLColumnExpression

from app.infrastructure.db.models.ofm.codes import DictG
from app.infrastructure.db.models.ofm.udmurtneft_n import (
    Reservoir2,
    ResPty,
    WellEvents,
    WellFacility,
    WellHdr,
    WellHdrPty,
)

from .branches import select_well_branch
from .density import select_water_density
from .perfs import select_bottom_perf, select_top_perf
from .rates import select_rates
from .stock import select_well_stock_hist
from .well_reservoir import select_well_reservoir_id

_WELL_RADIUS_PROPERTY_ID = "1071381"
_COMPRESSIBILITY_FACTOR = 0.00001
_WELL_FACILITY_GRP = 3730
_WELL_FACILITY_ID = 1294983
_FRAC_EVENT_DESCRIPTIONS = ("GTT", "GTM_DB")
_FRAC_EVENT_MASK = "%ГРП%"


def _select_field_code():
    """Код месторождения из словаря по идентификатору месторождения."""
    return (
        select(func.max(DictG.code))
        .where(DictG.id == WellHdr.field)
        .scalar_subquery()
        .correlate(WellHdr)
    )


def _select_facility_radius(diameter: SQLColumnExpression) -> ScalarSelect:
    """Половина диаметра эксплуатационной колонны.

    Учитывается только оборудование с ``FACILITY_ID = 1294983``
    («Эксплуатационная колонна внутренняя», ``CODE = YQ0040``): группа
    ``FACILITY_GRP = 3730`` объединяет все элементы конструкции скважины
    (кондуктор, техническую колонну, ряды эксплуатационной колонны),
    и без фильтра ``MAX`` возвращал диаметр не того элемента.

    Диаметр хранится в тех же единицах, что и радиус в ``WELL_HDR_PTY``,
    поэтому делится пополам. Дубликаты сводятся к одному значению,
    чтобы избежать ``ORA-01427``.

    Неположительный диаметр — незаполненное значение: отфильтровывается,
    поэтому подзапрос возвращает ``NULL`` и ``COALESCE`` в
    ``select_properties`` переходит к следующему источнику.

    Диаметры берутся по эксплуатационной колонне базового номера
    скважины: конструкция заведена за ``UWI`` без суффикса ствола,
    поэтому у выбранного ствола она ищется по
    ``coalesce(parent_uwi, uwi)``. Иначе подзапрос возвращал ``NULL``
    и радиус не попадал в отчёт.
    """
    return (
        select(func.max(diameter) / 2)
        .where(
            WellFacility.uwi == func.coalesce(WellHdr.parent_uwi, WellHdr.uwi),
            WellFacility.facility_grp == _WELL_FACILITY_GRP,
            WellFacility.facility_id == _WELL_FACILITY_ID,
            diameter > 0,
        )
        .scalar_subquery()
        .correlate(WellHdr)
    )


def _select_well_radius():
    """Радиус скважины; дубликаты сводятся к одному значению.

    Справочный радиус, как и диаметры эксплуатационной колонны,
    заведён за базовым номером скважины, поэтому у выбранного ствола он
    ищется по ``coalesce(parent_uwi, uwi)``.
    """
    return (
        select(func.max(WellHdrPty.num_val))
        .where(
            WellHdrPty.uwi == func.coalesce(WellHdr.parent_uwi, WellHdr.uwi),
            WellHdrPty.property_id == _WELL_RADIUS_PROPERTY_ID,
        )
        .scalar_subquery()
        .correlate(WellHdr)
    )


def _select_latest_frac_date():
    """Дата последнего ГРП по выбранному стволу и пласту на дату."""
    return (
        select(func.max(WellEvents.end_date))
        .where(
            WellEvents.uwi == WellHdr.uwi,
            WellEvents.reservoir_id == select_well_reservoir_id(),
            WellEvents.description.in_(_FRAC_EVENT_DESCRIPTIONS),
            func.udmurtneft_n.dg_des(WellEvents.event_type).like(
                _FRAC_EVENT_MASK
            ),
            WellEvents.end_date <= bindparam("on_date"),
        )
        .scalar_subquery()
        .correlate(WellHdr)
    )


def select_properties() -> Select:
    stock = select_well_stock_hist()
    rates = select_rates().subquery("rates")
    return select(
        func.udmurtneft_n.dg_des(bindparam("field_id")).label("field"),
        bindparam("well").label("well"),
        WellHdr.well_name.label("branch"),
        func.udmurtneft_n.dg_des(bindparam("reservoir_id")).label("reservoir"),
        bindparam("on_date").label("on_date"),
        _select_field_code().label("field_code"),
        WellHdr.elevation,
        func.abs(ResPty.abs_depth_owc).label("abs_depth_owc"),
        ResPty.separated_oil_density.label("surface_oil_density"),
        func.coalesce(select_water_density(), ResPty.water_density).label(
            "water_density"
        ),
        ResPty.initial_layer_pressure.label("init_resp"),
        ResPty.bubble_point_pressure.label("bubble_resp"),
        ResPty.gas_factor,
        ResPty.layer_oil_dyn_viscosity.label("oil_viscosity"),
        ResPty.layer_water_dyn_viscosity.label("water_viscosity"),
        # OIL_COMPRESSIBILITY фактически хранит объёмный коэффициент нефти
        ResPty.oil_compressibility.label("oil_fvf"),
        ResPty.layer_oil_density.label("reservoir_oil_density"),
        ResPty.layer_temperature.label("reservoir_temperature"),
        (_COMPRESSIBILITY_FACTOR * ResPty.layer_oil_compressibility).label(
            "oil_compressibility"
        ),
        (_COMPRESSIBILITY_FACTOR * ResPty.water_compressibility).label(
            "water_compressibility"
        ),
        select_top_perf().label("top_perf"),
        select_bottom_perf().label("bottom_perf"),
        # приоритет источников радиуса: внутренний диаметр э/к базового
        # номера скважины, затем внешний, затем справочный радиус
        # из WELL_HDR_PTY
        func.coalesce(
            _select_facility_radius(WellFacility.inner_diameter),
            _select_facility_radius(WellFacility.outer_diameter),
            _select_well_radius(),
        ).label("well_radius"),
        _select_latest_frac_date().label("latest_frac_date"),
        rates.c.oil_rate,
        rates.c.liq_rate,
        rates.c.watercut,
        rates.c.tr_bhp,
        func.udmurtneft_n.dg_des(WellHdr.operator).label("region"),
        func.udmurtneft_n.dg_des(WellHdr.agent).label("workshop"),
        WellHdr.rig_no.label("pad"),
        func.udmurtneft_n.dg_des(WellHdr.hole_direction).label("wellbore"),
        func.udmurtneft_n.dg_des(stock.c.prod_class).label("well_mode"),
        func.udmurtneft_n.dg_sdes(stock.c.prod_class).label("well_mode_sdes"),
        func.udmurtneft_n.dg_sdes(stock.c.prod_method).label("well_lift"),
        func.udmurtneft_n.dg_sdes(stock.c.status).label("well_status"),
    ).where(
        WellHdr.uwi.in_(select_well_branch()),
        # пласт выбран по базовому id словаря, а в reservoir2 он записан
        # в кодировке месторождения — той, что числится за стволом
        Reservoir2.reservoir_id == select_well_reservoir_id(),
        Reservoir2.field_code == WellHdr.field,
        Reservoir2.district == WellHdr.district,
        Reservoir2.existence_type == "ACTUAL",
        ResPty.reservoir_s == Reservoir2.reservoir_s,
        stock.c.uwi == func.coalesce(WellHdr.parent_uwi, WellHdr.uwi),
    )
