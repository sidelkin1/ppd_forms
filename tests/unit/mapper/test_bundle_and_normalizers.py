from datetime import date

import pandas as pd
import pytest

from app.core.models.dto import (
    InjWellDatabaseDB,
    MonthlyReportDB,
    NeighborhoodDB,
    NewStrategyInjDB,
    NewStrategyOilDB,
    RegexReplaceDB,
    SimpleReplaceDB,
    WellProfileDB,
    WellTestDB,
)
from app.infrastructure.db.dao.complex.reporters.well_test import (
    WellTestHistoryReporter,
)
from app.infrastructure.db.mappers import ReplaceMappers, normalizers
from tests.mocks.reporters import LocalWellTestMock, OfmWellTestMock


def _sample_mappers() -> ReplaceMappers:
    return ReplaceMappers.build(
        field_rows=[
            RegexReplaceDB(
                group="Kien", pattern=r"\s*рудин.*", replace="Киенгопское"
            ),
        ],
        reservoir_rows=[
            RegexReplaceDB(
                group="Vr_Bsh",
                pattern=r"верейско-башкирский",
                replace="Вр+Бш",
                order=2,
            ),
            RegexReplaceDB(
                group="Tur",
                pattern=r"турнейский",
                replace="Тур",
                order=1,
            ),
        ],
        layer_rows=[
            SimpleReplaceDB(group="Pd-I", replace="П1", order=1),
            SimpleReplaceDB(group="Pd-II", replace="П2", order=2),
            SimpleReplaceDB(group="Pd-I+II", replace="Pd-I,Pd-II", order=0),
        ],
        gtm_rows=[
            SimpleReplaceDB(group="Доп.перф.", replace="Дострел"),
        ],
        delimiter=",",
    )


def test_replace_mappers_build_and_layer_isolation() -> None:
    mappers = _sample_mappers()

    assert mappers.field["Рудинское"] == "Киенгопское"
    assert mappers.reservoir["Верейско-башкирский"] == "Вр+Бш"
    assert (
        mappers.multi_reservoir["Верейско-башкирский,Турнейский"]
        == "Тур,Вр+Бш"
    )
    assert (
        mappers.multi_split_reservoir["Верейско-башкирский; Турнейский"]
        == "Тур,Вр+Бш"
    )
    # Оба LayerMapper (split=False и sort=True) работают независимо.
    assert mappers.layer["Pd-I"] == "П1"
    assert mappers.layer["Pd-I+II"] == "П1,П2"
    assert mappers.multi_layer["Pd-II,Pd-I"] == "П1,П2"
    assert mappers.gtm["Доп.перф."] == "Дострел"


def test_replace_mappers_empty_and_snapshot_isolation() -> None:
    empty = ReplaceMappers.empty()
    assert empty.field["Рудинское"] == "Рудинское"
    assert empty.reservoir["Турнейский"] == "Турнейский"
    assert empty.gtm["Доп.перф."] == "Доп.перф."

    snap_v1 = ReplaceMappers.build(
        field_rows=[RegexReplaceDB(group="F", pattern="old", replace="V1")],
        reservoir_rows=(),
        layer_rows=(),
        gtm_rows=(),
    )
    snap_v2 = ReplaceMappers.build(
        field_rows=[RegexReplaceDB(group="F", pattern="old", replace="V2")],
        reservoir_rows=(),
        layer_rows=(),
        gtm_rows=(),
    )
    assert snap_v1.field["old"] == "V1"
    assert snap_v2.field["old"] == "V2"


def test_replace_mappers_merges_same_group_patterns() -> None:
    mappers = ReplaceMappers.build(
        field_rows=[
            RegexReplaceDB(group="Kien", pattern=r"рудин.*", replace="Киен"),
            RegexReplaceDB(group="Kien", pattern=r"киен.*", replace="Киен"),
        ],
        reservoir_rows=(),
        layer_rows=(),
        gtm_rows=(),
    )

    assert mappers.field["Рудинское"] == "Киен"
    assert mappers.field["Киенгопское"] == "Киен"


def test_replace_mappers_rejects_conflicting_group_rules() -> None:
    with pytest.raises(ValueError, match="Конфликт правил для группы"):
        ReplaceMappers.build(
            field_rows=[
                RegexReplaceDB(group="F", pattern="a", replace="A", order=1),
                RegexReplaceDB(group="F", pattern="b", replace="B", order=1),
            ],
            reservoir_rows=(),
            layer_rows=(),
            gtm_rows=(),
        )


def test_normalize_new_strategy_inj() -> None:
    mappers = _sample_mappers()
    d = date(2025, 1, 1)
    base = NewStrategyInjDB(
        field="Рудинское",
        well="12г",
        reservoir="Верейско-башкирский; Турнейский",
        gtm_description="desc",
        gtm_date=d,
        oil_recovery=1.0,
        effect_end=None,
        gtm_group="grp",
        oil_rate=None,
        gtm_problem="prob",
        reservoir_neighbs="Верейско-башкирский; Турнейский",
        neighbs="1г, 2в1",
    )

    ns_inj = normalizers.normalize_new_strategy_inj(base, mappers)
    assert ns_inj.field == "Киенгопское"
    assert ns_inj.well == "12G"
    assert ns_inj.reservoir == "Тур,Вр+Бш"
    assert ns_inj.reservoir_neighbs == "Тур,Вр+Бш"
    assert ns_inj.neighbs == "1G,2B1"

    with_nones = normalizers.normalize_new_strategy_inj(
        base.model_copy(update={"reservoir_neighbs": None, "neighbs": None}),
        mappers,
    )
    assert with_nones.reservoir_neighbs is None
    assert with_nones.neighbs is None


def test_normalize_new_strategy_oil() -> None:
    mappers = _sample_mappers()
    d = date(2025, 1, 1)

    ns_oil = normalizers.normalize_new_strategy_oil(
        NewStrategyOilDB(
            field="Рудинское",
            well="12г",
            reservoir_before="Верейско-башкирский",
            reservoir_after="Турнейский",
            vnr_date=d,
            gtm_name="Доп.перф.",
            start_date=d,
        ),
        mappers,
    )
    assert ns_oil.field == "Киенгопское"
    assert ns_oil.well == "12G"
    assert ns_oil.reservoir_before == "Вр+Бш"
    assert ns_oil.reservoir_after == "Тур"
    assert ns_oil.gtm_name == "Дострел"


def test_normalize_inj_well_database() -> None:
    mappers = _sample_mappers()

    inj_db = normalizers.normalize_inj_well_database(
        InjWellDatabaseDB(field="Рудинское", well="12г"), mappers
    )
    assert inj_db.field == "Киенгопское"
    assert inj_db.well == "12G"


def test_normalize_neighborhood() -> None:
    mappers = _sample_mappers()

    neighb = normalizers.normalize_neighborhood(
        NeighborhoodDB(
            field="Рудинское",
            reservoir="Турнейский",
            well="12в1",
            neighbs="1в2, 2г",
        ),
        mappers,
    )
    assert neighb.field == "Киенгопское"
    assert neighb.reservoir == "Тур"
    assert neighb.well == "12"
    assert neighb.neighbs == "1,2G"


def test_normalize_well_test() -> None:
    mappers = _sample_mappers()
    d = date(2025, 1, 1)
    base = WellTestDB(
        field="Рудинское",
        well="12в1",
        reservoir="Турнейский",
        layer="Турнейский",
        well_type="НЕФ",
        well_test="КВД",
        start_date=d,
        end_date=d,
        oil_perm=None,
        wat_perm=None,
        liq_perm=None,
        skin_factor=None,
        resp_owc=100.0,
        prod_index=None,
        frac_length=None,
        reliability=None,
        curator=None,
        well_status=None,
    )

    wt_no_layer = normalizers.normalize_well_test(base, mappers)
    assert wt_no_layer.field == "Киенгопское"
    assert wt_no_layer.well == "12"
    assert wt_no_layer.reservoir == "Тур"
    assert wt_no_layer.layer is None

    wt_with_layer = normalizers.normalize_well_test(
        base.model_copy(update={"layer": "Башкирский A4"}),
        mappers,
    )
    assert wt_with_layer.layer == "A4"

    wt_none_layer = normalizers.normalize_well_test(
        base.model_copy(update={"layer": None}),
        mappers,
    )
    assert wt_none_layer.layer is None


def test_normalize_well_profile() -> None:
    mappers = _sample_mappers()
    d = date(2025, 1, 1)
    base = WellProfileDB(
        field="F1",
        uwi="U1",
        well_name="12",
        well_type=None,
        rec_date=d,
        cid_all="Верейско-башкирский,Турнейский",
        cid_layer="Верейско-башкирский,Турнейский",
        layer="Pd-II,Pd-I",
        top=100.0,
        bottom=200.0,
        abstop=None,
        absbotm=None,
        diff_absorp=None,
        tot_absorp=None,
        liq_rate=None,
        remarks=None,
    )

    profile = normalizers.normalize_well_profile(base, mappers)
    assert profile.cid_all == "Тур,Вр+Бш"
    assert profile.cid_layer == "Тур,Вр+Бш"
    assert profile.layer == "П1,П2"

    with_nones = normalizers.normalize_well_profile(
        base.model_copy(update={"cid_layer": None, "layer": None}),
        mappers,
    )
    assert with_nones.cid_layer is None
    assert with_nones.layer is None


def test_normalize_monthly_report() -> None:
    mappers = _sample_mappers()
    d = date(2025, 1, 1)

    mer = normalizers.normalize_monthly_report(
        MonthlyReportDB(
            field="F1",
            well_name="12",
            cid_all="Верейско-башкирский,Турнейский",
            cid="Тур",
            dat_rep=d,
            oil=1.0,
            oil_v=1.0,
            water_v=1.0,
            water=1.0,
            days=1.0,
            cum_oil_v=1.0,
            cum_water_v=1.0,
            cum_water=1.0,
            oil_fvf=None,
        ),
        mappers,
    )
    assert mer.cid_all == "Тур,Вр+Бш"


@pytest.mark.asyncio
async def test_well_test_history_reporter_normalizes_where_params() -> None:
    history = LocalWellTestMock(pd.DataFrame())
    reporter = WellTestHistoryReporter(
        history=history,
        ofm=OfmWellTestMock(),
        mappers=_sample_mappers(),
    )

    await reporter.get_well_gtms("Рудинское", "12в1", date(2025, 6, 1), 6)
    await reporter.get_well_tests(
        "Рудинское",
        "12в1",
        ["Верейско-башкирский; Турнейский", "Турнейский"],
        date(2025, 6, 1),
    )

    gtm_call = history.calls[0]
    assert gtm_call["method"] == "read_gtms"
    assert gtm_call["field"] == "Киенгопское"
    assert gtm_call["well"] == "12B1"

    gdis_call = history.calls[1]
    assert gdis_call["method"] == "read_tests"
    assert gdis_call["field"] == "Киенгопское"
    assert gdis_call["well"] == "12"
    assert gdis_call["reservoirs"] == ["Тур,Вр+Бш", "Тур"]
