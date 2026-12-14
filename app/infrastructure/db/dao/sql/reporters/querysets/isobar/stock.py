"""Итоговая выборка фонда сводной «Изобары».

Объединяет три источника стволов: история фонда, открытые НЛД-интервалы
и обычные открытые перфорации (``open_perfs``). При совпадении тройки
«скважина, базовый объект, ствол» побеждает источник с меньшим
приоритетом: фонд (0) → НЛД (1) → открытая перфорация (2). Давления
техрежима выделены в ``tr_data`` и склеиваются только с текущими
стволами фонда.
"""

from typing import Any

from sqlalchemy import (
    Date,
    and_,
    bindparam,
    case,
    cast,
    func,
    literal,
    null,
    select,
    union_all,
)
from sqlalchemy.orm import aliased
from sqlalchemy.sql.expression import Select
from sqlalchemy.sql.selectable import Subquery

from app.core.models.enums import IsobarStatus
from app.infrastructure.db.models.ofm.codes import DictG
from app.infrastructure.db.models.ofm.udmurtneft_n import (
    Reservoir2,
    ResPty,
    WellHdr,
    WellStockHist,
    WellStockHistExt,
)

from .common import base_reservoir_id, cid_column
from .nld_perfs import select_nld_wellbores
from .open_perfs import select_open_wellbores
from .tr_data import select_tmp_pressures

_SLOTS = ("1", "2", "3")
_STOCK_COLUMNS = (
    "field",
    "uwi",
    "well_name",
    "parent",
    "reservoir",
    "cid",
    "type_",
    "status",
    "has_open_perf",
    "p_init",
    "p_bubble",
)
# приоритет источника при совпадении ключа ствола
_FUND = 0
_NLD = 1
_OPEN_PERF = 2


def _select_wellbores() -> Subquery:
    """Стволы фонда, НЛД и открытой перфорации с приоритетом источника.

    По каждой тройке «скважина, объект работы, ствол» берём последнюю
    дату истории фонда: она равна дате фонда у текущего ствола и более
    ранняя у прежних. Объект резолвится к базовому (``mr`` → id), иначе
    смена объекта на ИЖВ и обратно давала бы лишние прежние стволы.

    К истории добавляются стволы с открытыми НЛД-интервалами и стволы с
    обычной открытой на дату отчёта перфорацией, которых в фонде нет: у
    них нет последней даты, а приоритет источника выше. Если тройка есть
    в нескольких источниках, побеждает меньший приоритет: фонд → НЛД →
    открытая перфорация. ``last_date`` берётся максимумом только из ветки
    фонда — у НЛД и открытых перфораций своей даты нет.

    ``raw_reservoir_id`` — исходный ``ora{n}``: ключ склейки с
    ``reservoir2`` (PVT) и техрежимом, где объект хранится в кодировке
    месторождения. Для НЛД это ``layer_id``, для открытой перфорации —
    объект по ГИС (``well_log_result_sublayers.reservoir``) с fallback на
    ``layer_id``. Для текущего ствола (слот на дату фонда) предпочитается
    базовый объект (``raw_reservoir_id == reservoir_id``): у ИЖВ в
    ``reservoir2`` и техрежиме бывают отдельные записи с другими
    значениями. Для прежнего ствола берётся ``ora`` последней записи по
    дате — базовый или ИЖВ, без предпочтения. При победе НЛД или
    открытой перфорации ``raw_reservoir_id`` берётся из победившего
    источника.
    """
    stock_date: Any = bindparam("stock_date")
    parts = []
    for slot in _SLOTS:
        reservoir = getattr(WellStockHistExt, f"ora{slot}")
        wellbore = getattr(WellStockHistExt, f"bs{slot}")
        parts.append(
            select(
                WellStockHistExt.uwi.label("uwi"),
                base_reservoir_id().label("reservoir_id"),
                reservoir.label("raw_reservoir_id"),
                wellbore.label("bs_uwi"),
                WellStockHistExt.status_date.label("status_date"),
            )
            .select_from(WellStockHistExt)
            .join(DictG, DictG.id == reservoir)
            .where(
                WellStockHistExt.status_date <= stock_date,
                wellbore.is_not(None),
                reservoir.is_not(None),
            )
        )
    history = union_all(*parts).subquery("history")
    # Для каждой тройки берём последнюю запись фонда по дате. Приоритет
    # базового объекта действует только среди слотов на stock_date:
    # техрежим хранит текущее имя, и при обоих слотах надо брать базовое,
    # а не ИЖВ. Для прежних стволов берём raw последней записи — базовый
    # или ИЖВ. Три уровня сортировки дают детерминированный выбор при
    # равных датах.
    on_stock = history.c.status_date == stock_date
    base_flag = history.c.raw_reservoir_id == history.c.reservoir_id
    grouped_ranked = select(
        history.c.uwi,
        history.c.reservoir_id,
        history.c.raw_reservoir_id,
        history.c.bs_uwi,
        history.c.status_date.label("last_date"),
        func.row_number()
        .over(
            partition_by=(
                history.c.uwi,
                history.c.reservoir_id,
                history.c.bs_uwi,
            ),
            order_by=(
                history.c.status_date.desc(),
                case((and_(on_stock, base_flag), 0), else_=1),
                case((on_stock, 0), else_=1),
                case((base_flag, 0), else_=1),
                history.c.raw_reservoir_id.desc(),
            ),
        )
        .label("rn"),
    ).subquery("grouped_ranked")
    fund = select(
        grouped_ranked.c.uwi,
        grouped_ranked.c.reservoir_id,
        grouped_ranked.c.raw_reservoir_id,
        grouped_ranked.c.bs_uwi,
        grouped_ranked.c.last_date,
        literal(_FUND).label("source"),
    ).where(grouped_ranked.c.rn == 1)
    nld_wellbores = select_nld_wellbores()
    nld = select(
        nld_wellbores.c.uwi,
        nld_wellbores.c.reservoir_id,
        nld_wellbores.c.raw_reservoir_id,
        nld_wellbores.c.bs_uwi,
        cast(null(), Date).label("last_date"),
        literal(_NLD).label("source"),
    ).select_from(nld_wellbores)
    opened_wellbores = select_open_wellbores()
    opened = select(
        opened_wellbores.c.uwi,
        opened_wellbores.c.reservoir_id,
        opened_wellbores.c.raw_reservoir_id,
        opened_wellbores.c.bs_uwi,
        cast(null(), Date).label("last_date"),
        literal(_OPEN_PERF).label("source"),
    ).select_from(opened_wellbores)
    combined = union_all(fund, nld, opened).subquery("combined")
    key = (combined.c.uwi, combined.c.reservoir_id, combined.c.bs_uwi)
    # Победитель — строка с наименьшим приоритетом источника; при равном
    # приоритете порядок доводится до однозначного, чтобы результат был
    # воспроизводим между запусками. last_date — максимум по тройке: своя
    # дата есть только у фонда, поэтому она и останется.
    ranked = select(
        combined.c.uwi,
        combined.c.reservoir_id,
        combined.c.raw_reservoir_id,
        combined.c.bs_uwi,
        combined.c.source,
        func.max(combined.c.last_date)
        .over(partition_by=key)
        .label("last_date"),
        func.max(case((combined.c.source == _OPEN_PERF, 1), else_=0))
        .over(partition_by=key)
        .label("has_open_perf"),
        func.row_number()
        .over(
            partition_by=key,
            order_by=(
                combined.c.source,
                combined.c.last_date.desc(),
                combined.c.raw_reservoir_id.desc(),
            ),
        )
        .label("rn"),
    ).subquery("ranked")
    return (
        select(
            ranked.c.uwi,
            ranked.c.reservoir_id,
            ranked.c.bs_uwi,
            ranked.c.last_date,
            ranked.c.raw_reservoir_id,
            ranked.c.source,
            ranked.c.has_open_perf,
        )
        .where(ranked.c.rn == 1)
        .subquery("wellbores")
    )


def _select_stock() -> Select:
    """Текущий фонд, НЛД, прежние стволы и открытые перфорации.

    Признак текущего ствола — последняя дата, совпадающая с датой фонда.
    Состояние назначается строго по приоритету источника: актуальная
    запись фонда сохраняет состояние ОФМ, прежний ствол фонда получает
    «стар. ствол», затем идут «НЛД» и «открыт. перф.». Справочники и PVT
    подключаются через LEFT JOIN: объект мог уйти из актуального
    справочника, и тогда строка остаётся без PVT-свойств.

    Характер работы (``type_``) у НЛД и открытой перфорации берётся из
    состояния скважины на дату фонда — через ``coalesce(last_date,
    stock_date)``, как и раньше для открытой перфорации. Признак
    ``has_open_perf`` пробрасывается в итоговую выборку фонда.
    """
    wellbores = _select_wellbores()
    reservoir = func.udmurtneft_n.dg_des(wellbores.c.reservoir_id)
    is_current = wellbores.c.last_date == bindparam("stock_date")
    is_fund = wellbores.c.source == _FUND
    is_nld = wellbores.c.source == _NLD
    branch = aliased(WellHdr)
    parent = aliased(WellHdr)
    return (
        select(
            func.udmurtneft_n.dg_des(WellHdr.field).label("field"),
            func.coalesce(WellHdr.parent_uwi, WellHdr.uwi).label("uwi"),
            branch.well_name.label("well_name"),
            parent.well_name.label("parent"),
            reservoir.label("reservoir"),
            cid_column().label("cid"),
            wellbores.c.reservoir_id.label("reservoir_id"),
            wellbores.c.raw_reservoir_id.label("raw_reservoir_id"),
            func.udmurtneft_n.dg_sdes(WellStockHist.prod_class).label("type_"),
            case(
                (
                    and_(is_fund, is_current),
                    func.udmurtneft_n.dg_sdes(WellStockHist.status),
                ),
                (is_fund, literal(IsobarStatus.old_wellbore.value)),
                (is_nld, literal(IsobarStatus.nld.value)),
                else_=literal(IsobarStatus.open_perf.value),
            ).label("status"),
            wellbores.c.has_open_perf.label("has_open_perf"),
            ResPty.initial_layer_pressure.label("p_init"),
            ResPty.bubble_point_pressure.label("p_bubble"),
        )
        .select_from(wellbores)
        .join(branch, branch.uwi == wellbores.c.bs_uwi)
        .join(WellHdr, WellHdr.uwi == wellbores.c.uwi)
        .join(
            parent,
            parent.uwi == func.coalesce(WellHdr.parent_uwi, WellHdr.uwi),
        )
        .outerjoin(
            WellStockHist,
            and_(
                WellStockHist.uwi == wellbores.c.uwi,
                # у ствола с открытой перфорацией или НЛД своей даты нет —
                # берём характер работы из текущего состояния скважины
                WellStockHist.status_date
                == func.coalesce(
                    wellbores.c.last_date, bindparam("stock_date")
                ),
            ),
        )
        .outerjoin(
            Reservoir2,
            and_(
                # reservoir2.reservoir_id — VARCHAR2 с сырым ora; джойн
                # идёт в строковом домене по исходному ora{n}
                Reservoir2.reservoir_id
                == func.to_char(wellbores.c.raw_reservoir_id),
                Reservoir2.field_code == WellHdr.field,
                Reservoir2.district == WellHdr.district,
                Reservoir2.existence_type == "ACTUAL",
            ),
        )
        .outerjoin(ResPty, ResPty.reservoir_s == Reservoir2.reservoir_s)
        .outerjoin(DictG, DictG.id == wellbores.c.reservoir_id)
    )


def select_stock() -> Select:
    """Фонд со всеми стволами объектов, PVT-свойства и давления.

    В фонд входят текущие стволы объектов, все прежние («стар. ствол»),
    стволы с открытым НЛД-интервалом («НЛД») и стволы с открытой
    перфорацией, которых в фонде нет («открыт. перф.»). Для каждой
    строки возвращается признак ``has_open_perf``.
    """
    stock = _select_stock().subquery("stock")
    stock_keys = select(
        *(stock.c[column] for column in _STOCK_COLUMNS),
        func.lower(func.udmurtneft_n.dg_des(stock.c.raw_reservoir_id)).label(
            "reservoir_lower"
        ),
    ).subquery("stock_keys")
    pressures = select_tmp_pressures()
    # техрежим склеивается только с текущими стволами: у прежних стволов,
    # НЛД и стволов с открытой перфорацией case ниже оставляет p_tr и
    # p_bhp пустыми (NULL). Склейка идёт по исходному ora на дату фонда —
    # техрежим хранит объект текстом, и это описание совпадает с ним.
    is_current = ~func.coalesce(stock_keys.c.status, "").in_(
        (
            IsobarStatus.old_wellbore.value,
            IsobarStatus.nld.value,
            IsobarStatus.open_perf.value,
        )
    )
    return (
        select(
            *(stock_keys.c[column] for column in _STOCK_COLUMNS),
            case((is_current, pressures.c.p_tr)).label("p_tr"),
            case((is_current, pressures.c.p_bhp)).label("p_bhp"),
        )
        .select_from(stock_keys)
        .outerjoin(
            pressures,
            and_(
                stock_keys.c.uwi == pressures.c.uwi,
                stock_keys.c.reservoir_lower == pressures.c.layer_id,
            ),
        )
        # Reservoir2/ResPty подключаются через LEFT JOIN и при нескольких
        # совпадениях дают дубли строк (как в pvt_props.py).
        .distinct()
    )
