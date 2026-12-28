from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager, contextmanager
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.common.config.models.paths import Paths
from app.common.paths import PathProvider
from app.core.config.models.app import AppSettings
from app.core.models.dto import (
    CompensationResponse,
    DatabaseResponse,
    ExcelResponse,
    FnvResponse,
    InjLossResponse,
    IsobarResponse,
    JobStamp,
    MatbalResponse,
    MatrixResponse,
    MmbResponse,
    OilLossResponse,
    OppPerYearResponse,
    OwcRespResponse,
    ProfileResponse,
    TaskCompensation,
    TaskDatabase,
    TaskExcel,
    TaskFNV,
    TaskInjLoss,
    TaskIsobar,
    TaskMatbal,
    TaskMatrix,
    TaskMmb,
    TaskOilLoss,
    TaskOppPerYear,
    TaskOwcResp,
    TaskProfile,
    TaskUtils,
    TaskWellTest,
    UneftFieldDB,
    UneftReservoirDB,
    UtilsResponse,
    WellTestResponse,
)
from app.core.models.enums import (
    ExcelTableName,
    LoadMode,
    LossMode,
    OfmTableName,
    ReportName,
    UtilsTableName,
    WellTest,
)
from app.core.services.entrypoints.context import (
    WorkerContext,
    find_context,
    get_context,
    set_context,
)
from app.core.services.entrypoints.handlers.loads import (
    load_database,
    load_excel,
    load_replace,
)
from app.core.services.entrypoints.handlers.reports import (
    create_compensation_report,
    create_fnv_report,
    create_inj_loss_report,
    create_isobar_report,
    create_matbal_report,
    create_matrix_report,
    create_mmb_report,
    create_oil_loss_report,
    create_opp_per_year_report,
    create_owc_resp_report,
    create_profile_report,
    create_well_test_report,
)
from app.core.utils.process_pool import ProcessPoolManager
from app.infrastructure.db.mappers import ReplaceMappers
from app.infrastructure.files.config.models.csv import CsvSettings
from app.infrastructure.provider import DbProvider
from app.infrastructure.wiring import (
    OfmUnavailableError,
    ReporterFactory,
    SourceFactory,
)
from tests.mocks.factories import ReporterFactoryMock


class _SpyLoader:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def refresh(self, **params: Any) -> None:
        self.calls.append(("refresh", params))

    async def reload(self, **params: Any) -> None:
        self.calls.append(("reload", params))


class _FakeProvider(DbProvider):
    @asynccontextmanager
    async def local_session(self):
        yield object()

    @contextmanager
    def ofm_session(self):
        yield object()


class _FakeLoaderFactory:
    def __init__(self, loader: _SpyLoader) -> None:
        self._loader = loader
        self.created: list[tuple[str, tuple[Any, ...]]] = []

    def excel(
        self,
        table: ExcelTableName,
        file: Path,
        delimiter: str,
        mappers: ReplaceMappers,
    ) -> _SpyLoader:
        self.created.append(("excel", (table, file, delimiter, mappers)))
        return self._loader

    def ofm(
        self,
        table: OfmTableName,
        ofm_session: Any,
        mappers: ReplaceMappers,
    ) -> _SpyLoader:
        self.created.append(("ofm", (table, ofm_session, mappers)))
        return self._loader

    def replace(
        self, table: UtilsTableName, file: Path, delimiter: str = ","
    ) -> _SpyLoader:
        self.created.append(("replace", (table, file, delimiter)))
        return self._loader


class _StubWorkerContext(WorkerContext):
    def __init__(
        self,
        base: WorkerContext,
        *,
        fake_loaders: _FakeLoaderFactory | None = None,
        mappers: ReplaceMappers | None = None,
    ) -> None:
        super().__init__(
            app_config=base.app_config,
            csv_config=base.csv_config,
            paths=base.paths,
            pool=base.pool,
            provider=base.provider,
            sources=base.sources,
            reporters=base.reporters,
        )
        object.__setattr__(self, "_fake_loaders", fake_loaders)
        object.__setattr__(
            self, "_stub_mappers", mappers or ReplaceMappers.empty()
        )
        object.__setattr__(self, "_load_mappers_calls", 0)

    def loaders(self, session: Any) -> Any:
        fake = object.__getattribute__(self, "_fake_loaders")
        if fake is not None:
            return fake
        return super().loaders(session)

    async def load_mappers(self) -> ReplaceMappers:
        calls = object.__getattribute__(self, "_load_mappers_calls")
        object.__setattr__(self, "_load_mappers_calls", calls + 1)
        return object.__getattribute__(self, "_stub_mappers")

    @property
    def load_mappers_calls(self) -> int:
        return object.__getattribute__(self, "_load_mappers_calls")


def _make_context(
    tmp_path: Path,
    *,
    provider: DbProvider | None = None,
    reporters: ReporterFactory | None = None,
) -> tuple[WorkerContext, PathProvider]:
    files_dir = tmp_path / "files"
    site_dir = tmp_path / "site"
    data_dir = tmp_path / "data"
    files_dir.mkdir(exist_ok=True)
    site_dir.mkdir(exist_ok=True)
    data_dir.mkdir(exist_ok=True)
    path_provider = PathProvider(
        Paths(
            base_dir=tmp_path,
            app_dir=tmp_path,
            data_dir=data_dir,
            file_dir=files_dir,
            site_dir=site_dir,
        )
    )
    wc = WorkerContext(
        app_config=AppSettings(),
        csv_config=CsvSettings(),
        paths=path_provider,
        pool=ProcessPoolManager(max_workers=1),
        provider=provider or DbProvider(),
        sources=SourceFactory(),
        reporters=reporters or ReporterFactory(local_pool=None, ofm_pool=None),
    )
    return wc, path_provider


def _fail_fast_report_cases() -> list[
    tuple[
        str,
        Callable[[Any, dict[str, Any]], Awaitable[None]],
        Any,
        type[Exception],
        str | None,
    ]
]:
    job = JobStamp(user_id="u1")
    field = UneftFieldDB(id=1, name="F1")
    reservoir = UneftReservoirDB(id=1, name="R1")
    d1 = date(2025, 1, 1)
    d2 = date(2025, 12, 31)
    return [
        (
            "profile",
            create_profile_report,
            ProfileResponse(
                task=TaskProfile(
                    name=ReportName.profile, date_from=d1, date_to=d2
                ),
                job=job,
            ),
            RuntimeError,
            None,
        ),
        (
            "inj_loss",
            create_inj_loss_report,
            InjLossResponse(
                task=TaskInjLoss(
                    name=ReportName.inj_loss,
                    mode=LossMode.first_rate,
                    date_from=d1,
                    date_to=d2,
                    neighbs_from_ns_ppd=True,
                ),
                job=job,
            ),
            RuntimeError,
            None,
        ),
        (
            "matrix",
            create_matrix_report,
            MatrixResponse(
                task=TaskMatrix(
                    name=ReportName.matrix,
                    date_from=d1,
                    date_to=d2,
                    base_period=1,
                    pred_period=12,
                    excludes=[],
                    on_date=d2,
                    wells=None,
                ),
                job=job,
            ),
            RuntimeError,
            None,
        ),
        (
            "oil_loss",
            create_oil_loss_report,
            OilLossResponse(
                task=TaskOilLoss(
                    name=ReportName.oil_loss,
                    mode=LossMode.first_rate,
                    date_from=d1,
                    date_to=d2,
                ),
                job=job,
            ),
            RuntimeError,
            None,
        ),
        (
            "opp_per_year",
            create_opp_per_year_report,
            OppPerYearResponse(
                task=TaskOppPerYear(
                    name=ReportName.opp_per_year, date_from=d1, date_to=d2
                ),
                job=job,
            ),
            OfmUnavailableError,
            None,
        ),
        (
            "isobar_ofm_unavailable",
            create_isobar_report,
            IsobarResponse(
                task=TaskIsobar(
                    name=ReportName.isobar,
                    file="isobar.xlsm",
                    previous_date=d1,
                    on_date=d2,
                    stock_date=d2,
                ),
                job=job,
            ),
            OfmUnavailableError,
            "isobar.xlsm",
        ),
        (
            "isobar_missing_upload",
            create_isobar_report,
            IsobarResponse(
                task=TaskIsobar(
                    name=ReportName.isobar,
                    file="missing.xlsm",
                    previous_date=d1,
                    on_date=d2,
                    stock_date=d2,
                ),
                job=job,
            ),
            FileNotFoundError,
            None,
        ),
        (
            "fnv",
            create_fnv_report,
            FnvResponse(
                task=TaskFNV(
                    name=ReportName.fnv,
                    field=field,
                    min_radius=0,
                    alternative=False,
                ),
                job=job,
            ),
            OfmUnavailableError,
            None,
        ),
        (
            "matbal",
            create_matbal_report,
            MatbalResponse(
                task=TaskMatbal(
                    name=ReportName.matbal,
                    field=field,
                    reservoirs=[reservoir],
                    wells=[],
                    alternative=False,
                ),
                job=job,
            ),
            OfmUnavailableError,
            None,
        ),
        (
            "mmb",
            create_mmb_report,
            MmbResponse(
                task=TaskMmb(
                    name=ReportName.mmb, file="tank.xlsx", alternative=False
                ),
                job=job,
            ),
            OfmUnavailableError,
            None,
        ),
        (
            "compensation",
            create_compensation_report,
            CompensationResponse(
                task=TaskCompensation(
                    name=ReportName.compensation, on_date=d2
                ),
                job=job,
            ),
            OfmUnavailableError,
            None,
        ),
        (
            "well_test",
            create_well_test_report,
            WellTestResponse(
                task=TaskWellTest(
                    name=ReportName.well_test,
                    file="well_test.xlsx",
                    gtm_period=6,
                    gdis_period=3,
                    radius=300,
                ),
                job=job,
            ),
            OfmUnavailableError,
            None,
        ),
        (
            "owc_resp",
            create_owc_resp_report,
            OwcRespResponse(
                task=TaskOwcResp(
                    name=ReportName.owc_resp,
                    field=field,
                    reservoir=reservoir,
                    well="W1",
                    pressure=100.0,
                    depth=1000.0,
                    well_test=WellTest.pressure,
                    on_date=date(2025, 10, 20),
                ),
                job=job,
            ),
            OfmUnavailableError,
            None,
        ),
    ]


def test_worker_context_validates_job_fields(tmp_path: Path) -> None:
    wc, _ = _make_context(tmp_path)
    try:
        assert find_context({}) is None
        ctx: dict[str, Any] = {}
        set_context(ctx, wc)
        assert get_context(ctx) is wc
        assert find_context(ctx) is wc

        with pytest.raises(ValueError, match="user_id"):
            wc.upload(JobStamp(user_id=None), "a.xlsx")

        with pytest.raises(ValueError, match="user_id"):
            wc.result_dir(JobStamp(user_id=""))
    finally:
        wc.pool.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", [LoadMode.refresh, LoadMode.reload])
async def test_load_excel_dispatches_mode(
    tmp_path: Path, mode: LoadMode
) -> None:
    base_wc, path_provider = _make_context(tmp_path, provider=_FakeProvider())
    spy = _SpyLoader()
    fake_loaders = _FakeLoaderFactory(spy)
    mappers = ReplaceMappers.empty()
    wc = _StubWorkerContext(
        base_wc, fake_loaders=fake_loaders, mappers=mappers
    )
    ctx: dict[str, Any] = {}
    set_context(ctx, wc)
    response = ExcelResponse(
        task=TaskExcel(
            table=ExcelTableName.ns_ppd, mode=mode, file="input.xlsx"
        ),
        job=JobStamp(user_id="u1"),
    )
    try:
        await load_excel(response, ctx)
    finally:
        wc.pool.close()

    assert spy.calls == [(mode.value, {})]
    assert wc.load_mappers_calls == 1
    assert fake_loaders.created == [
        (
            "excel",
            (
                ExcelTableName.ns_ppd,
                path_provider.upload_dir("u1") / "input.xlsx",
                wc.app_config.delimiter,
                mappers,
            ),
        )
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", [LoadMode.refresh, LoadMode.reload])
async def test_load_database_dispatches_mode_with_dates(
    tmp_path: Path, mode: LoadMode
) -> None:
    base_wc, _ = _make_context(tmp_path, provider=_FakeProvider())
    spy = _SpyLoader()
    fake_loaders = _FakeLoaderFactory(spy)
    mappers = ReplaceMappers.empty()
    wc = _StubWorkerContext(
        base_wc, fake_loaders=fake_loaders, mappers=mappers
    )
    ctx: dict[str, Any] = {}
    set_context(ctx, wc)
    response = DatabaseResponse(
        task=TaskDatabase(
            table=OfmTableName.report,
            mode=mode,
            date_from=date(2025, 1, 1),
            date_to=date(2025, 2, 1),
        ),
        job=JobStamp(user_id="u1"),
    )
    try:
        await load_database(response, ctx)
    finally:
        wc.pool.close()

    assert spy.calls == [
        (
            mode.value,
            {"date_from": date(2025, 1, 1), "date_to": date(2025, 2, 1)},
        )
    ]
    assert wc.load_mappers_calls == 1
    assert len(fake_loaders.created) == 1
    assert fake_loaders.created[0][0] == "ofm"
    assert fake_loaders.created[0][1][0] is OfmTableName.report
    assert fake_loaders.created[0][1][2] is mappers


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", [LoadMode.refresh, LoadMode.reload])
async def test_load_replace_updates_table_without_loading_mappers(
    tmp_path: Path, mode: LoadMode
) -> None:
    base_wc, path_provider = _make_context(tmp_path, provider=_FakeProvider())
    spy = _SpyLoader()
    fake_loaders = _FakeLoaderFactory(spy)
    wc = _StubWorkerContext(base_wc, fake_loaders=fake_loaders)
    ctx: dict[str, Any] = {}
    set_context(ctx, wc)
    response = UtilsResponse(
        task=TaskUtils(
            table=UtilsTableName.field, mode=mode, file="fields.csv"
        ),
        job=JobStamp(user_id="u1"),
    )
    try:
        await load_replace(response, ctx)
    finally:
        wc.pool.close()

    assert spy.calls == [(mode.value, {})]
    assert wc.load_mappers_calls == 0
    assert fake_loaders.created == [
        (
            "replace",
            (
                UtilsTableName.field,
                path_provider.upload_dir("u1") / "fields.csv",
                wc.app_config.delimiter,
            ),
        )
    ]


@pytest.mark.asyncio
async def test_mappers_reports_fail_when_local_pool_unavailable(
    tmp_path: Path,
) -> None:
    """После загрузки мапперов отчёты падают без local_pool."""
    base_wc, path_provider = _make_context(
        tmp_path,
        reporters=ReporterFactoryMock(local_pool=None, ofm_pool=None),
    )
    wc = _StubWorkerContext(base_wc)
    (path_provider.upload_dir("u1") / "isobar.xlsm").write_bytes(b"stub")
    ctx: dict[str, Any] = {}
    set_context(ctx, wc)
    d1 = date(2025, 1, 1)
    d2 = date(2025, 12, 31)
    job = JobStamp(user_id="u1")
    try:
        with pytest.raises(RuntimeError, match="Локальная БД"):
            await create_matrix_report(
                MatrixResponse(
                    task=TaskMatrix(
                        name=ReportName.matrix,
                        date_from=d1,
                        date_to=d2,
                        base_period=1,
                        pred_period=12,
                        excludes=[],
                        on_date=d2,
                        wells=None,
                    ),
                    job=job,
                ),
                ctx,
            )
        with pytest.raises(RuntimeError, match="Локальная БД"):
            await create_isobar_report(
                IsobarResponse(
                    task=TaskIsobar(
                        name=ReportName.isobar,
                        file="isobar.xlsm",
                        previous_date=d1,
                        on_date=d2,
                        stock_date=d2,
                    ),
                    job=job,
                ),
                ctx,
            )
        with pytest.raises(RuntimeError, match="Локальная БД"):
            await create_well_test_report(
                WellTestResponse(
                    task=TaskWellTest(
                        name=ReportName.well_test,
                        file="well_test.xlsx",
                        gtm_period=6,
                        gdis_period=3,
                        radius=300,
                    ),
                    job=job,
                ),
                ctx,
            )
    finally:
        wc.pool.close()

    assert wc.load_mappers_calls == 3
    assert not (path_provider.file_dir / "u1" / "results").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case_id", "handler", "response", "exc_type", "upload_file"),
    _fail_fast_report_cases(),
    ids=lambda val: val if isinstance(val, str) else None,
)
async def test_reports_do_not_create_result_dir_on_fail_fast_error(
    tmp_path: Path,
    case_id: str,
    handler: Callable[[Any, dict[str, Any]], Awaitable[None]],
    response: Any,
    exc_type: type[Exception],
    upload_file: str | None,
) -> None:
    del case_id
    wc, path_provider = _make_context(tmp_path)
    if upload_file is not None:
        (path_provider.upload_dir("u1") / upload_file).write_bytes(b"stub")
    ctx: dict[str, Any] = {}
    set_context(ctx, wc)
    try:
        with pytest.raises(exc_type):
            await handler(response, ctx)
    finally:
        wc.pool.close()

    assert not (path_provider.file_dir / "u1" / "results").exists()
