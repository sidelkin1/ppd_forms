from pathlib import Path

import pytest

from app.core.models.enums import ExcelTableName, InitTable, UtilsTableName
from app.infrastructure.db.dao.complex import initializers, loaders
from app.infrastructure.wiring import (
    LoaderFactory,
    OfmUnavailableError,
    ReporterFactory,
    SourceFactory,
)


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("fnv", ()),
        ("opp_per_year", ()),
        ("matbal", ()),
        ("mmb", (Path("mmb.xlsx"),)),
        ("compensation", ()),
        ("owc_resp", ()),
        ("ofm_isobar", ()),
        ("isobar", (Path("isobar.xlsx"),)),
        ("ofm_well_test", ()),
        ("well_test_history", ()),
        ("well_test", (Path("wt.xlsx"), ",")),
    ],
)
def test_reporter_factory_raises_without_ofm_pool(
    method: str, args: tuple
) -> None:
    factory = ReporterFactory(local_pool=None, ofm_pool=None)

    with pytest.raises(OfmUnavailableError, match="OFM"):
        getattr(factory, method)(*args)


@pytest.mark.parametrize(
    ("table", "expected_cls"),
    [
        (ExcelTableName.ns_ppd, loaders.NewStrategyInjLoader),
        (ExcelTableName.ns_oil, loaders.NewStrategyOilLoader),
        (ExcelTableName.inj_db, loaders.InjWellDatabaseLoader),
        (ExcelTableName.neighbs, loaders.NeighborhoodLoader),
        (ExcelTableName.gdis, loaders.WellTestLoader),
    ],
)
def test_loader_factory_excel_returns_expected_class(
    table: ExcelTableName, expected_cls: type
) -> None:
    factory = LoaderFactory(session=None, sources=SourceFactory())  # type: ignore[arg-type]

    loader = factory.excel(table, Path("input.xlsx"), ",")

    assert isinstance(loader, expected_cls)


@pytest.mark.parametrize(
    ("table", "expected_cls"),
    [
        (UtilsTableName.field, loaders.FieldReplaceLoader),
        (UtilsTableName.reservoir, loaders.ReservoirReplaceLoader),
        (UtilsTableName.layer, loaders.LayerReplaceLoader),
        (UtilsTableName.gtm, loaders.GtmReplaceLoader),
    ],
)
def test_loader_factory_replace_returns_expected_class(
    table: UtilsTableName, expected_cls: type
) -> None:
    factory = LoaderFactory(session=None, sources=SourceFactory())  # type: ignore[arg-type]

    loader = factory.replace(table, Path("replace.csv"))

    assert isinstance(loader, expected_cls)


@pytest.mark.parametrize(
    ("table", "expected_cls"),
    [
        (InitTable.field_replace, initializers.FieldReplaceInitializer),
        (
            InitTable.reservoir_replace,
            initializers.ReservoirReplaceInitializer,
        ),
        (InitTable.layer_replace, initializers.LayerReplaceInitializer),
        (InitTable.gtm_replace, initializers.GtmReplaceInitializer),
        (InitTable.monthly_report, initializers.MonthlyReportInitializer),
        (InitTable.well_profile, initializers.WellProfileInitializer),
        (
            InitTable.inj_well_database,
            initializers.InjWellDatabaseInitializer,
        ),
        (InitTable.neighborhood, initializers.NeighborhoodInitializer),
        (InitTable.new_strategy_inj, initializers.NewStrategyInjInitializer),
        (InitTable.new_strategy_oil, initializers.NewStrategyOilInitializer),
        (InitTable.well_test, initializers.WellTestInitializer),
    ],
)
def test_loader_factory_initializer_returns_expected_class(
    table: InitTable, expected_cls: type
) -> None:
    factory = LoaderFactory(session=None, sources=SourceFactory())  # type: ignore[arg-type]

    initializer = factory.initializer(table, Path("seed.csv"))

    assert isinstance(initializer, expected_cls)
