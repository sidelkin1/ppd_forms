from typing import Any

from app.core.config.main import get_mmb_settings, get_well_test_defaults
from app.core.models.dto import (
    CompensationResponse,
    DatabaseResponse,
    ExcelResponse,
    FieldsResponse,
    FnvResponse,
    InjLossResponse,
    IsobarResponse,
    MatbalResponse,
    MatrixResponse,
    MmbResponse,
    OilLossResponse,
    OppPerYearResponse,
    OwcRespResponse,
    ProfileResponse,
    ProlongResponse,
    ReservoirsResponse,
    UneftFieldDB,
    UneftReservoirDB,
    UneftWellDB,
    UtilsResponse,
    WellsResponse,
    WellTestResponse,
)
from app.core.models.enums import ExcelTableName, LossMode, OfmTableName
from app.core.services.entrypoints.context import get_context
from app.core.services.entrypoints.registry import WorkRegistry
from app.core.services.reports import (
    compensation_report,
    fnv_report,
    inj_loss_report,
    isobar_report,
    matbal_report,
    matrix_report,
    mmb_report,
    oil_loss_report,
    opp_per_year_report,
    owc_resp_report,
    profile_report,
    prolong_report,
    well_test_report,
)
from app.core.services.reports.inj_loss import InjLossDeps
from app.core.services.reports.isobar.main import IsobarDeps
from app.core.services.reports.matbal import MatbalDeps
from app.core.services.reports.matrix import MatrixDeps
from app.core.services.reports.mmb import MmbDeps
from app.core.services.reports.oil_loss import OilLossDeps
from app.core.services.reports.opp_per_year import OppPerYearDeps
from app.core.services.reports.owc_resp import OwcRespDeps, OwcRespTemplates
from app.core.services.reports.profile import ProfileDeps
from app.core.services.reports.prolong import ProlongDeps
from app.core.services.reports.well_test import (
    WellTestDeps,
    WellTestReportDeps,
    WellTestSettings,
)
from app.core.services.uneft import uneft_fields, uneft_reservoirs, uneft_wells
from app.core.utils.concurrency_limit import concurrency_limit
from app.initial_data import initialize_mapper

registry = WorkRegistry()


@registry.add("excel:ns_ppd:refresh")
async def refresh_ns_ppd(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).excel(
            ExcelTableName.ns_ppd, path, wc.app_config.delimiter
        )
        await loader.refresh()


@registry.add("excel:ns_ppd:reload")
async def reload_ns_ppd(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).excel(
            ExcelTableName.ns_ppd, path, wc.app_config.delimiter
        )
        await loader.reload()


@registry.add("excel:ns_oil:refresh")
async def refresh_ns_oil(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).excel(
            ExcelTableName.ns_oil, path, wc.app_config.delimiter
        )
        await loader.refresh()


@registry.add("excel:ns_oil:reload")
async def reload_ns_oil(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).excel(
            ExcelTableName.ns_oil, path, wc.app_config.delimiter
        )
        await loader.reload()


@registry.add("excel:inj_db:refresh")
async def refresh_inj_db(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).excel(
            ExcelTableName.inj_db, path, wc.app_config.delimiter
        )
        await loader.refresh()


@registry.add("excel:inj_db:reload")
async def reload_inj_db(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).excel(
            ExcelTableName.inj_db, path, wc.app_config.delimiter
        )
        await loader.reload()


@registry.add("excel:neighbs:refresh")
async def refresh_neighbs(
    response: ExcelResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).excel(
            ExcelTableName.neighbs, path, wc.app_config.delimiter
        )
        await loader.refresh()


@registry.add("excel:neighbs:reload")
async def reload_neighbs(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).excel(
            ExcelTableName.neighbs, path, wc.app_config.delimiter
        )
        await loader.reload()


@registry.add("excel:gdis:refresh")
async def refresh_gdis(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).excel(
            ExcelTableName.gdis, path, wc.app_config.delimiter
        )
        await loader.refresh()


@registry.add("excel:gdis:reload")
async def reload_gdis(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).excel(
            ExcelTableName.gdis, path, wc.app_config.delimiter
        )
        await loader.reload()


@registry.add("database:report:refresh")
async def refresh_mer(response: DatabaseResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    with wc.provider.ofm_session() as ofm_session:
        async with wc.provider.local_session() as local_session:
            loader = wc.loaders(local_session).ofm(
                OfmTableName.report, ofm_session
            )
            await loader.refresh(
                date_from=response.task.date_from,
                date_to=response.task.date_to,
            )


@registry.add("database:report:reload")
async def reload_mer(response: DatabaseResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    with wc.provider.ofm_session() as ofm_session:
        async with wc.provider.local_session() as local_session:
            loader = wc.loaders(local_session).ofm(
                OfmTableName.report, ofm_session
            )
            await loader.reload(
                date_from=response.task.date_from,
                date_to=response.task.date_to,
            )


@registry.add("database:profile:refresh")
async def refresh_opp(response: DatabaseResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    with wc.provider.ofm_session() as ofm_session:
        async with wc.provider.local_session() as local_session:
            loader = wc.loaders(local_session).ofm(
                OfmTableName.profile, ofm_session
            )
            await loader.refresh(
                date_from=response.task.date_from,
                date_to=response.task.date_to,
            )


@registry.add("report:profile")
async def create_profile_report(
    response: ProfileResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await profile_report(
        response.task,
        wc.result_dir(response.job),
        ProfileDeps(
            dao=wc.reporters.profile(),
            pool=wc.pool,
            delimiter=wc.app_config.delimiter,
        ),
    )


@registry.add("report:inj_loss:first_rate")
async def create_first_rate_inj_loss_report(
    response: InjLossResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await inj_loss_report(
        response.task,
        wc.result_dir(response.job),
        InjLossDeps(
            dao=wc.reporters.inj_loss(LossMode.first_rate),
            pool=wc.pool,
            delimiter=wc.app_config.delimiter,
        ),
    )


@registry.add("report:inj_loss:max_rate")
async def create_max_rate_inj_loss_report(
    response: InjLossResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await inj_loss_report(
        response.task,
        wc.result_dir(response.job),
        InjLossDeps(
            dao=wc.reporters.inj_loss(LossMode.max_rate),
            pool=wc.pool,
            delimiter=wc.app_config.delimiter,
        ),
    )


@registry.add("report:oil_loss:first_rate")
async def create_first_rate_oil_loss_report(
    response: OilLossResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await oil_loss_report(
        response.task,
        wc.result_dir(response.job),
        OilLossDeps(
            dao=wc.reporters.oil_loss(LossMode.first_rate),
            pool=wc.pool,
        ),
    )


@registry.add("report:oil_loss:max_rate")
async def create_max_rate_oil_loss_report(
    response: OilLossResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await oil_loss_report(
        response.task,
        wc.result_dir(response.job),
        OilLossDeps(
            dao=wc.reporters.oil_loss(LossMode.max_rate),
            pool=wc.pool,
        ),
    )


@registry.add("report:opp_per_year")
async def create_opp_per_year_report(
    response: OppPerYearResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await opp_per_year_report(
        response.task,
        wc.result_dir(response.job),
        OppPerYearDeps(dao=wc.reporters.opp_per_year(), pool=wc.pool),
    )


@registry.add("report:matrix")
async def create_matrix_report(
    response: MatrixResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    upload_dir = wc.upload_dir(response.job)
    await matrix_report(
        response.task,
        wc.result_dir(response.job),
        MatrixDeps(
            dao=wc.reporters.matrix(upload_dir, response.task.wells),
            pool=wc.pool,
            delimiter=wc.app_config.delimiter,
        ),
    )


@registry.add("report:isobar")
async def create_isobar_report(
    response: IsobarResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    template = wc.upload(response.job, response.task.file)
    if not template.exists():
        raise FileNotFoundError(f"Файл {response.task.file} не найден")
    await isobar_report(
        response.task,
        wc.result_dir(response.job),
        IsobarDeps(
            template=template,
            dao=wc.reporters.isobar(template),
            pool=wc.pool,
        ),
    )


@registry.add("report:fnv")
async def create_fnv_report(
    response: FnvResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    limit = concurrency_limit("fnv", wc.app_config.fnv_concurrency)
    async with limit:
        await fnv_report(
            response.task,
            wc.result_dir(response.job),
            wc.reporters.fnv(),
        )


@registry.add("report:matbal")
async def create_matbal_report(
    response: MatbalResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await matbal_report(
        response.task,
        wc.result_dir(response.job),
        MatbalDeps(
            template=wc.data_dir / "matbal_template.xlsm",
            dao=wc.reporters.matbal(),
            pool=wc.pool,
        ),
    )


@registry.add("report:prolong")
async def create_prolong_report(
    response: ProlongResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    upload_dir = wc.upload_dir(response.job)
    await prolong_report(
        response.task,
        wc.result_dir(response.job),
        ProlongDeps(
            expected=wc.sources.prolong_expected(
                upload_dir / response.task.expected
            ),
            actual=upload_dir / response.task.actual,
            pool=wc.pool,
            csv_config=wc.csv_config,
        ),
    )


@registry.add("report:mmb")
async def create_mmb_report(
    response: MmbResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    await mmb_report(
        response.task,
        wc.result_dir(response.job),
        MmbDeps(
            dao=wc.reporters.mmb(path),
            pool=wc.pool,
            delimiter=wc.app_config.delimiter,
            csv_config=wc.csv_config,
            mmb_config=get_mmb_settings(),
        ),
    )


@registry.add("report:compensation")
async def create_compensation_report(
    response: CompensationResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await compensation_report(
        response.task,
        wc.result_dir(response.job),
        wc.reporters.compensation(),
    )


@registry.add("report:well_test")
async def create_well_test_report(
    response: WellTestResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    await well_test_report(
        response.task,
        wc.result_dir(response.job),
        WellTestReportDeps(
            template=wc.data_dir / "well_test_template.xlsx",
            dao=wc.reporters.well_test(path, wc.app_config.delimiter),
            pool=wc.pool,
        ),
    )


@registry.add("report:owc_resp")
async def create_owc_resp_report(
    response: OwcRespResponse, ctx: dict[str, Any]
) -> None:
    """Отчёт ``owc_resp`` вместе с заполненным шаблоном ГДИС.

    Все файлы отчёта, включая ``well_test_template.xlsx``, формируются
    сервисом ``owc_resp_report`` и упаковываются там же в один архив.
    """
    wc = get_context(ctx)
    data_dir = wc.data_dir
    await owc_resp_report(
        response.task,
        wc.result_dir(response.job),
        OwcRespDeps(
            templates=OwcRespTemplates(
                calculator=data_dir / "owc_resp_template.xlsx",
                analytics=data_dir / "analytics_template.xlsx",
                rn_vega=data_dir / "rn_vega_template.xlsx",
            ),
            dao=wc.reporters.owc_resp(),
            well_test=WellTestDeps(
                template=data_dir / "well_test_template.xlsx",
                dao=wc.reporters.well_test_history(),
                pool=wc.pool,
            ),
            well_test_settings=WellTestSettings.from_defaults(
                get_well_test_defaults()
            ),
            pool=wc.pool,
        ),
    )


@registry.add("uneft:fields")
async def get_fields(
    response: FieldsResponse, ctx: dict[str, Any]
) -> UneftFieldDB | list[UneftFieldDB] | None:
    wc = get_context(ctx)
    with wc.provider.ofm_session() as ofm_session:
        async with wc.provider.redis() as redis:
            dao = wc.sources.uneft(
                ofm_session, redis, wc.app_config.keep_result
            )
            return await uneft_fields(
                response.task.stock, response.task.field_id, dao
            )


@registry.add("uneft:reservoirs")
async def get_reservoirs(
    response: ReservoirsResponse, ctx: dict[str, Any]
) -> list[UneftReservoirDB]:
    wc = get_context(ctx)
    with wc.provider.ofm_session() as ofm_session:
        async with wc.provider.redis() as redis:
            dao = wc.sources.uneft(
                ofm_session, redis, wc.app_config.keep_result
            )
            return await uneft_reservoirs(response.task.field_id, dao)


@registry.add("uneft:wells")
async def get_wells(
    response: WellsResponse, ctx: dict[str, Any]
) -> list[UneftWellDB]:
    wc = get_context(ctx)
    with wc.provider.ofm_session() as ofm_session:
        async with wc.provider.redis() as redis:
            dao = wc.sources.uneft(
                ofm_session, redis, wc.app_config.keep_result
            )
            return await uneft_wells(
                response.task.stock, response.task.field_id, dao
            )


@registry.add("utils:field:refresh")
@registry.add("utils:field:reload")
async def load_field_replace(
    response: UtilsResponse, ctx: dict[str, Any]
) -> None:
    await _load_replace(response, ctx)


@registry.add("utils:reservoir:refresh")
@registry.add("utils:reservoir:reload")
async def load_reservoir_replace(
    response: UtilsResponse, ctx: dict[str, Any]
) -> None:
    await _load_replace(response, ctx)


@registry.add("utils:layer:refresh")
@registry.add("utils:layer:reload")
async def load_layer_replace(
    response: UtilsResponse, ctx: dict[str, Any]
) -> None:
    await _load_replace(response, ctx)


@registry.add("utils:gtm:refresh")
@registry.add("utils:gtm:reload")
async def load_gtm_replace(
    response: UtilsResponse, ctx: dict[str, Any]
) -> None:
    await _load_replace(response, ctx)


async def _load_replace(response: UtilsResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.provider.local_session() as session:
        loader = wc.loaders(session).replace(response.task.table, path)
        await getattr(loader, response.task.mode)()
    await initialize_mapper(wc.provider)
