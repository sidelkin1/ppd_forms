from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from app.core.models.enums import (
    ExcelTableName,
    InitTable,
    LossMode,
    OfmTableName,
    UtilsTableName,
)
from app.infrastructure.db.dao.complex import initializers, loaders
from app.infrastructure.db.dao.complex.initializers.base import (
    BaseInitializer,
)
from app.infrastructure.db.dao.complex.loaders.csv_loader import CsvLoader
from app.infrastructure.db.dao.complex.loaders.excel_loader import ExcelLoader
from app.infrastructure.db.dao.complex.loaders.ofm_loader import OfmLoader
from app.infrastructure.db.mappers import ReplaceMappers, normalizers
from app.infrastructure.provider import DbProvider
from app.infrastructure.wiring import (
    LoaderFactory,
    OfmUnavailableError,
    ReporterFactory,
    SourceFactory,
    load_mappers,
)
from tests.mocks.factories import SourceFactoryMock

_EMPTY_MAPPERS = ReplaceMappers.empty()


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
        ("isobar", (Path("isobar.xlsx"), _EMPTY_MAPPERS)),
        ("ofm_well_test", ()),
        ("well_test_history", (_EMPTY_MAPPERS,)),
        ("well_test", (Path("wt.xlsx"), ",", _EMPTY_MAPPERS)),
    ],
)
def test_reporter_factory_raises_without_ofm_pool(
    method: str, args: tuple
) -> None:
    factory = ReporterFactory(local_pool=None, ofm_pool=None)

    with pytest.raises(OfmUnavailableError, match="OFM"):
        getattr(factory, method)(*args)


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("profile", ()),
        ("inj_loss", (LossMode.first_rate,)),
        ("inj_loss", (LossMode.max_rate,)),
        ("oil_loss", (LossMode.first_rate,)),
        ("oil_loss", (LossMode.max_rate,)),
        ("matrix", (Path("uploads"), None, _EMPTY_MAPPERS)),
        ("local_isobar", ()),
        ("local_well_test", ()),
    ],
)
def test_reporter_factory_raises_without_local_pool(
    method: str, args: tuple
) -> None:
    factory = ReporterFactory(local_pool=None, ofm_pool=None)

    with pytest.raises(RuntimeError, match="Локальная БД"):
        getattr(factory, method)(*args)


def test_db_provider_ofm_session_raises_without_pool() -> None:
    provider = DbProvider()

    with (
        pytest.raises(OfmUnavailableError, match="OFM"),
        provider.ofm_session(),
    ):
        pass


@pytest.mark.asyncio
async def test_db_provider_async_sessions_raise_without_pools() -> None:
    provider = DbProvider()

    with pytest.raises(RuntimeError, match="Локальная БД"):
        async with provider.local_session():
            pass

    with pytest.raises(RuntimeError, match="Redis"):
        async with provider.redis():
            pass


@pytest.mark.parametrize(
    ("table", "expected_cls", "expected_norm"),
    [
        (
            ExcelTableName.ns_ppd,
            loaders.NewStrategyInjLoader,
            normalizers.normalize_new_strategy_inj,
        ),
        (
            ExcelTableName.ns_oil,
            loaders.NewStrategyOilLoader,
            normalizers.normalize_new_strategy_oil,
        ),
        (
            ExcelTableName.inj_db,
            loaders.InjWellDatabaseLoader,
            normalizers.normalize_inj_well_database,
        ),
        (
            ExcelTableName.neighbs,
            loaders.NeighborhoodLoader,
            normalizers.normalize_neighborhood,
        ),
        (
            ExcelTableName.gdis,
            loaders.WellTestLoader,
            normalizers.normalize_well_test,
        ),
    ],
)
def test_loader_factory_excel_returns_expected_class(
    table: ExcelTableName,
    expected_cls: type,
    expected_norm: Callable[..., Any],
) -> None:
    factory = LoaderFactory(session=None, sources=SourceFactory())  # type: ignore[arg-type]

    loader = factory.excel(table, Path("input.xlsx"), ",", _EMPTY_MAPPERS)

    assert isinstance(loader, expected_cls)
    assert isinstance(loader.normalizer, partial)
    assert loader.normalizer.func is expected_norm
    assert loader.normalizer.keywords == {"mappers": _EMPTY_MAPPERS}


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

    loader = factory.replace(table, Path("replace.csv"), ";")

    assert isinstance(loader, expected_cls)
    assert isinstance(loader.validate, partial)
    assert loader.validate.func is load_mappers
    assert loader.validate.args == (None, ";")


@pytest.mark.parametrize(
    ("table", "expected_cls", "expected_norm"),
    [
        (
            OfmTableName.report,
            loaders.MonthlyReportLoader,
            normalizers.normalize_monthly_report,
        ),
        (
            OfmTableName.profile,
            loaders.WellProfileLoader,
            normalizers.normalize_well_profile,
        ),
    ],
)
def test_loader_factory_ofm_returns_expected_class(
    table: OfmTableName,
    expected_cls: type,
    expected_norm: Callable[..., Any],
) -> None:
    factory = LoaderFactory(session=None, sources=SourceFactoryMock())  # type: ignore[arg-type]

    loader = factory.ofm(table, ofm_session=None, mappers=_EMPTY_MAPPERS)  # type: ignore[arg-type]

    assert isinstance(loader, expected_cls)
    assert isinstance(loader.normalizer, partial)
    assert loader.normalizer.func is expected_norm
    assert loader.normalizer.keywords == {"mappers": _EMPTY_MAPPERS}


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
    ],
)
def test_loader_factory_replace_initializer_returns_expected_class(
    table: InitTable, expected_cls: type
) -> None:
    factory = LoaderFactory(session=None, sources=SourceFactory())  # type: ignore[arg-type]

    initializer = factory.replace_initializer(table, Path("seed.csv"))

    assert isinstance(initializer, expected_cls)
    assert initializer.normalizer is normalizers.identity


@pytest.mark.parametrize(
    ("table", "expected_cls", "expected_norm"),
    [
        (
            InitTable.monthly_report,
            initializers.MonthlyReportInitializer,
            normalizers.normalize_monthly_report,
        ),
        (
            InitTable.well_profile,
            initializers.WellProfileInitializer,
            normalizers.normalize_well_profile,
        ),
        (
            InitTable.inj_well_database,
            initializers.InjWellDatabaseInitializer,
            normalizers.normalize_inj_well_database,
        ),
        (
            InitTable.neighborhood,
            initializers.NeighborhoodInitializer,
            normalizers.normalize_neighborhood,
        ),
        (
            InitTable.new_strategy_inj,
            initializers.NewStrategyInjInitializer,
            normalizers.normalize_new_strategy_inj,
        ),
        (
            InitTable.new_strategy_oil,
            initializers.NewStrategyOilInitializer,
            normalizers.normalize_new_strategy_oil,
        ),
        (
            InitTable.well_test,
            initializers.WellTestInitializer,
            normalizers.normalize_well_test,
        ),
    ],
)
def test_loader_factory_data_initializer_returns_expected_class(
    table: InitTable,
    expected_cls: type,
    expected_norm: Callable[..., Any],
) -> None:
    factory = LoaderFactory(session=None, sources=SourceFactory())  # type: ignore[arg-type]

    initializer = factory.data_initializer(
        table, Path("seed.csv"), _EMPTY_MAPPERS
    )

    assert isinstance(initializer, expected_cls)
    assert isinstance(initializer.normalizer, partial)
    assert initializer.normalizer.func is expected_norm
    assert initializer.normalizer.keywords == {"mappers": _EMPTY_MAPPERS}


class _StubSource:
    def __init__(self, items: list[str]) -> None:
        self._items = items
        self.params: dict[str, Any] | None = None

    async def get_all(self) -> list[str]:
        return list(self._items)

    async def get_by_params(self, **params: Any) -> list[str]:
        self.params = params
        return list(self._items)


class _StubDest:
    def __init__(self, *, empty: bool = True) -> None:
        self._empty = empty
        self.events: list[tuple[str, Any]] = []

    async def is_empty(self) -> bool:
        return self._empty

    async def insert(self, objs: list[Any]) -> None:
        self.events.append(("insert", objs))

    async def refresh(self, objs: list[Any]) -> None:
        self.events.append(("refresh", objs))

    async def reload(self, objs: list[Any]) -> None:
        self.events.append(("reload", objs))

    async def commit(self) -> None:
        self.events.append(("commit", None))


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["refresh", "reload"])
async def test_excel_and_ofm_loaders_apply_normalizer(mode: str) -> None:
    src = _StubSource(["a", "b"])
    dst = _StubDest()
    excel_loader: ExcelLoader[Any, Any] = ExcelLoader(src, dst, str.upper)
    await getattr(excel_loader, mode)()
    assert dst.events == [(mode, ["A", "B"]), ("commit", None)]

    dst_ofm = _StubDest()
    ofm_loader: OfmLoader[Any, Any] = OfmLoader(src, dst_ofm, str.upper)
    await getattr(ofm_loader, mode)(date_from="2025-01-01")
    assert src.params == {"date_from": "2025-01-01"}
    assert dst_ofm.events == [(mode, ["A", "B"]), ("commit", None)]


@pytest.mark.asyncio
async def test_base_initializer_applies_normalizer_only_when_empty() -> None:
    src = _StubSource(["a", "b"])
    dst_empty = _StubDest(empty=True)
    await BaseInitializer(src, dst_empty, str.upper).initialize()
    assert dst_empty.events == [("insert", ["A", "B"]), ("commit", None)]

    dst_filled = _StubDest(empty=False)
    await BaseInitializer(src, dst_filled, str.upper).initialize()
    assert dst_filled.events == []


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["refresh", "reload"])
async def test_csv_loader_validates_before_commit(mode: str) -> None:
    src = _StubSource(["row"])
    dst = _StubDest()

    async def ok_validate() -> None:
        dst.events.append(("validate", None))

    loader: CsvLoader[Any, Any] = CsvLoader(src, dst, validate=ok_validate)
    await getattr(loader, mode)()
    assert dst.events == [
        (mode, ["row"]),
        ("validate", None),
        ("commit", None),
    ]

    dst_fail = _StubDest()

    async def bad_validate() -> None:
        dst_fail.events.append(("validate", None))
        raise ValueError("broken regex")

    failing: CsvLoader[Any, Any] = CsvLoader(
        src, dst_fail, validate=bad_validate
    )
    with pytest.raises(ValueError, match="broken regex"):
        await getattr(failing, mode)()
    assert dst_fail.events == [(mode, ["row"]), ("validate", None)]
