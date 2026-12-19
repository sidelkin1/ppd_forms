from contextlib import asynccontextmanager, contextmanager
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.common.config.models.paths import Paths
from app.common.paths import PathProvider
from app.core.config.models.app import AppSettings
from app.core.models.dto import (
    DatabaseResponse,
    ExcelResponse,
    FnvResponse,
    JobStamp,
    OwcRespResponse,
    TaskDatabase,
    TaskExcel,
    TaskFNV,
    TaskOwcResp,
    TaskUtils,
    UneftFieldDB,
    UneftReservoirDB,
    UtilsResponse,
)
from app.core.models.enums import (
    ExcelTableName,
    LoadMode,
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
from app.core.services.entrypoints.handlers import loads as loads_module
from app.core.services.entrypoints.handlers.loads import (
    load_database,
    load_excel,
    load_replace,
)
from app.core.services.entrypoints.handlers.reports import (
    create_fnv_report,
    create_owc_resp_report,
)
from app.core.utils.process_pool import ProcessPoolManager
from app.infrastructure.files.config.models.csv import CsvSettings
from app.infrastructure.provider import DbProvider
from app.infrastructure.wiring import (
    OfmUnavailableError,
    ReporterFactory,
    SourceFactory,
)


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
        self, table: ExcelTableName, file: Path, delimiter: str
    ) -> _SpyLoader:
        self.created.append(("excel", (table, file, delimiter)))
        return self._loader

    def ofm(self, table: OfmTableName, ofm_session: Any) -> _SpyLoader:
        self.created.append(("ofm", (table, ofm_session)))
        return self._loader

    def replace(self, table: UtilsTableName, file: Path) -> _SpyLoader:
        self.created.append(("replace", (table, file)))
        return self._loader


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
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: LoadMode
) -> None:
    wc, path_provider = _make_context(tmp_path, provider=_FakeProvider())
    spy = _SpyLoader()
    fake_loaders = _FakeLoaderFactory(spy)
    monkeypatch.setattr(WorkerContext, "loaders", lambda self, s: fake_loaders)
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
    assert fake_loaders.created == [
        (
            "excel",
            (
                ExcelTableName.ns_ppd,
                path_provider.upload_dir("u1") / "input.xlsx",
                wc.app_config.delimiter,
            ),
        )
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", [LoadMode.refresh, LoadMode.reload])
async def test_load_database_dispatches_mode_with_dates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: LoadMode
) -> None:
    wc, _ = _make_context(tmp_path, provider=_FakeProvider())
    spy = _SpyLoader()
    fake_loaders = _FakeLoaderFactory(spy)
    monkeypatch.setattr(WorkerContext, "loaders", lambda self, s: fake_loaders)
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
    assert len(fake_loaders.created) == 1
    assert fake_loaders.created[0][0] == "ofm"
    assert fake_loaders.created[0][1][0] is OfmTableName.report


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", [LoadMode.refresh, LoadMode.reload])
async def test_load_replace_reinitializes_mappers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: LoadMode
) -> None:
    provider = _FakeProvider()
    wc, _ = _make_context(tmp_path, provider=provider)
    spy = _SpyLoader()
    fake_loaders = _FakeLoaderFactory(spy)
    mapper_providers: list[DbProvider] = []

    async def fake_init_mapper(p: DbProvider) -> None:
        mapper_providers.append(p)

    monkeypatch.setattr(WorkerContext, "loaders", lambda self, s: fake_loaders)
    monkeypatch.setattr(loads_module, "initialize_mapper", fake_init_mapper)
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
    assert mapper_providers == [provider]


@pytest.mark.asyncio
async def test_ofm_reports_do_not_create_result_dir_when_ofm_unavailable(
    tmp_path: Path,
) -> None:
    wc, path_provider = _make_context(tmp_path)
    ctx: dict[str, Any] = {}
    set_context(ctx, wc)
    fnv_job = JobStamp(user_id="u1")
    owc_job = JobStamp(user_id="u1")
    fnv_resp = FnvResponse(
        task=TaskFNV(
            name=ReportName.fnv,
            field=UneftFieldDB(id=1, name="F1"),
            min_radius=0,
            alternative=False,
        ),
        job=fnv_job,
    )
    owc_resp = OwcRespResponse(
        task=TaskOwcResp(
            name=ReportName.owc_resp,
            field=UneftFieldDB(id=1, name="F1"),
            reservoir=UneftReservoirDB(id=1, name="R1"),
            well="W1",
            pressure=100.0,
            depth=1000.0,
            well_test=WellTest.pressure,
            on_date=date(2025, 10, 20),
        ),
        job=owc_job,
    )
    try:
        with pytest.raises(OfmUnavailableError):
            await create_fnv_report(fnv_resp, ctx)
        with pytest.raises(OfmUnavailableError):
            await create_owc_resp_report(owc_resp, ctx)
    finally:
        wc.pool.close()

    assert not (path_provider.file_dir / "u1" / "results").exists()
