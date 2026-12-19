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
from app.core.services.uneft import uneft_fields, uneft_reservoirs, uneft_wells
from app.core.utils.concurrency_limit import concurrency_limit
from app.infrastructure.holder import HolderDAO
from app.initial_data import initialize_mapper

registry = WorkRegistry()


@registry.add("excel:ns_ppd:refresh")
async def refresh_ns_ppd(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.local_dao(
        file_path=path, delimiter=wc.app_config.delimiter
    ) as holder:
        await holder.new_strategy_inj_loader.refresh()


@registry.add("excel:ns_ppd:reload")
async def reload_ns_ppd(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.local_dao(
        file_path=path, delimiter=wc.app_config.delimiter
    ) as holder:
        await holder.new_strategy_inj_loader.reload()


@registry.add("excel:ns_oil:refresh")
async def refresh_ns_oil(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.local_dao(file_path=path) as holder:
        await holder.new_strategy_oil_loader.refresh()


@registry.add("excel:ns_oil:reload")
async def reload_ns_oil(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.local_dao(file_path=path) as holder:
        await holder.new_strategy_oil_loader.reload()


@registry.add("excel:inj_db:refresh")
async def refresh_inj_db(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.local_dao(file_path=path) as holder:
        await holder.inj_well_database_loader.refresh()


@registry.add("excel:inj_db:reload")
async def reload_inj_db(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.local_dao(file_path=path) as holder:
        await holder.inj_well_database_loader.reload()


@registry.add("excel:neighbs:refresh")
async def refresh_neighbs(
    response: ExcelResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.local_dao(file_path=path) as holder:
        await holder.neighborhood_loader.refresh()


@registry.add("excel:neighbs:reload")
async def reload_neighbs(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.local_dao(file_path=path) as holder:
        await holder.neighborhood_loader.reload()


@registry.add("excel:gdis:refresh")
async def refresh_gdis(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.local_dao(file_path=path) as holder:
        await holder.well_test_loader.refresh()


@registry.add("excel:gdis:reload")
async def reload_gdis(response: ExcelResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.local_dao(file_path=path) as holder:
        await holder.well_test_loader.reload()


@registry.add("database:report:refresh")
async def refresh_mer(response: DatabaseResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    async with wc.ofm_local_dao() as holder:
        await holder.monthly_report_loader.refresh(
            date_from=response.task.date_from,
            date_to=response.task.date_to,
        )


@registry.add("database:report:reload")
async def reload_mer(response: DatabaseResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    async with wc.ofm_local_dao() as holder:
        await holder.monthly_report_loader.reload(
            date_from=response.task.date_from,
            date_to=response.task.date_to,
        )


@registry.add("database:profile:refresh")
async def refresh_opp(response: DatabaseResponse, ctx: dict[str, Any]) -> None:
    wc = get_context(ctx)
    async with wc.ofm_local_dao() as holder:
        await holder.well_profile_loader.refresh(
            date_from=response.task.date_from,
            date_to=response.task.date_to,
        )


@registry.add("report:profile")
async def create_profile_report(
    response: ProfileResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    async with wc.local_dao() as holder:
        await profile_report(
            wc.result_dir(response.job),
            response.task.date_from,
            response.task.date_to,
            holder.well_profile_reporter,
            wc.pool,
            wc.app_config.delimiter,
        )


@registry.add("report:inj_loss:first_rate")
async def create_first_rate_inj_loss_report(
    response: InjLossResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    async with wc.local_dao() as holder:
        await inj_loss_report(
            wc.result_dir(response.job),
            response.task.date_from,
            response.task.date_to,
            response.task.neighbs_from_ns_ppd,
            holder.first_rate_inj_loss_reporter,
            wc.pool,
            wc.app_config.delimiter,
        )


@registry.add("report:inj_loss:max_rate")
async def create_max_rate_inj_loss_report(
    response: InjLossResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    async with wc.local_dao() as holder:
        await inj_loss_report(
            wc.result_dir(response.job),
            response.task.date_from,
            response.task.date_to,
            response.task.neighbs_from_ns_ppd,
            holder.max_rate_inj_loss_reporter,
            wc.pool,
            wc.app_config.delimiter,
        )


@registry.add("report:oil_loss:first_rate")
async def create_first_rate_oil_loss_report(
    response: OilLossResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    async with wc.local_dao() as holder:
        await oil_loss_report(
            wc.result_dir(response.job),
            response.task.date_from,
            response.task.date_to,
            holder.first_rate_oil_loss_reporter,
            wc.pool,
        )


@registry.add("report:oil_loss:max_rate")
async def create_max_rate_oil_loss_report(
    response: OilLossResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    async with wc.local_dao() as holder:
        await oil_loss_report(
            wc.result_dir(response.job),
            response.task.date_from,
            response.task.date_to,
            holder.max_rate_oil_loss_reporter,
            wc.pool,
        )


@registry.add("report:opp_per_year")
async def create_opp_per_year_report(
    response: OppPerYearResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    async with wc.ofm_dao() as holder:
        await opp_per_year_report(
            wc.result_dir(response.job),
            response.task.date_from,
            response.task.date_to,
            holder.opp_per_year_reporter,
            wc.pool,
        )


@registry.add("report:matrix")
async def create_matrix_report(
    response: MatrixResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    path = wc.upload_dir(response.job)
    async with wc.local_dao(path=path, wells=response.task.wells) as holder:
        await matrix_report(
            wc.result_dir(response.job),
            response.task.date_from,
            response.task.date_to,
            response.task.base_period,
            response.task.pred_period,
            response.task.excludes,
            response.task.on_date,
            holder.matrix_reporter,
            wc.pool,
            wc.app_config.delimiter,
        )


@registry.add("report:isobar")
async def create_isobar_report(
    response: IsobarResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    template = wc.upload(response.job, response.task.file)
    if not template.exists():
        raise FileNotFoundError(f"Файл {response.task.file} не найден")
    async with wc.ofm_local_dao(path=template) as holder:
        await isobar_report(
            wc.result_dir(response.job),
            template,
            response.task.previous_date,
            response.task.on_date,
            response.task.stock_date,
            holder.isobar_reporter,
            wc.pool,
        )


@registry.add("report:fnv")
async def create_fnv_report(
    response: FnvResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    # лимит держим до открытия сессии OFM: arq тянет до 10 задач сразу,
    # ждущие лимит не должны занимать соединения с Oracle
    limit = concurrency_limit("fnv", wc.app_config.fnv_concurrency)
    async with limit, wc.ofm_dao() as holder:
        await fnv_report(
            wc.result_dir(response.job),
            response.task.field,
            response.task.min_radius,
            response.task.alternative,
            holder.fnv_reporter,
        )


@registry.add("report:matbal")
async def create_matbal_report(
    response: MatbalResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    async with wc.ofm_dao() as holder:
        await matbal_report(
            wc.result_dir(response.job),
            wc.data_dir / "matbal_template.xlsm",
            response.task.field,
            response.task.reservoirs,
            response.task.wells,
            response.task.alternative,
            holder.matbal_reporter,
            wc.pool,
        )


@registry.add("report:prolong")
async def create_prolong_report(
    response: ProlongResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    path = wc.upload_dir(response.job)
    holder = HolderDAO(file_path=path / response.task.expected)
    await prolong_report(
        wc.result_dir(response.job),
        holder.excel_prolong_expected,
        path / response.task.actual,
        response.task.interpolations,
        wc.pool,
        wc.csv_config,
    )


@registry.add("report:mmb")
async def create_mmb_report(
    response: MmbResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    mmb_config = get_mmb_settings()
    async with wc.ofm_dao(path=path) as holder:
        await mmb_report(
            wc.result_dir(response.job),
            response.task.alternative,
            holder.mmb_reporter,
            wc.pool,
            wc.app_config.delimiter,
            wc.csv_config,
            mmb_config,
        )


@registry.add("report:compensation")
async def create_compensation_report(
    response: CompensationResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    async with wc.ofm_dao() as holder:
        await compensation_report(
            wc.result_dir(response.job),
            response.task.on_date,
            holder.compensation_reporter,
        )


@registry.add("report:well_test")
async def create_well_test_report(
    response: WellTestResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.ofm_local_dao(
        path=path, delimiter=wc.app_config.delimiter
    ) as holder:
        await well_test_report(
            wc.result_dir(response.job),
            wc.data_dir / "well_test_template.xlsx",
            response.task.gtm_period,
            response.task.gdis_period,
            response.task.radius,
            holder.well_test_reporter,
            wc.pool,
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
    defaults = get_well_test_defaults()
    data_dir = wc.data_dir
    async with wc.ofm_local_dao() as holder:
        await owc_resp_report(
            wc.result_dir(response.job),
            data_dir / "owc_resp_template.xlsx",
            data_dir / "analytics_template.xlsx",
            data_dir / "rn_vega_template.xlsx",
            data_dir / "well_test_template.xlsx",
            response.task.field,
            response.task.reservoir,
            response.task.well,
            response.task.pressure,
            response.task.depth,
            response.task.well_test,
            response.task.on_date,
            defaults.gtm_period,
            defaults.gdis_period,
            defaults.radius,
            holder.owc_resp_reporter,
            holder.well_test_history_reporter,
            wc.pool,
        )


@registry.add("uneft:fields")
async def get_fields(
    response: FieldsResponse, ctx: dict[str, Any]
) -> UneftFieldDB | list[UneftFieldDB] | None:
    wc = get_context(ctx)
    async with wc.ofm_redis_dao(expires=wc.app_config.keep_result) as holder:
        results = await uneft_fields(
            response.task.stock, response.task.field_id, holder.uneft
        )
    return results


@registry.add("uneft:reservoirs")
async def get_reservoirs(
    response: ReservoirsResponse, ctx: dict[str, Any]
) -> list[UneftReservoirDB]:
    wc = get_context(ctx)
    async with wc.ofm_redis_dao(expires=wc.app_config.keep_result) as holder:
        results = await uneft_reservoirs(response.task.field_id, holder.uneft)
    return results


@registry.add("uneft:wells")
async def get_wells(
    response: WellsResponse, ctx: dict[str, Any]
) -> list[UneftWellDB]:
    wc = get_context(ctx)
    async with wc.ofm_redis_dao(expires=wc.app_config.keep_result) as holder:
        results = await uneft_wells(
            response.task.stock, response.task.field_id, holder.uneft
        )
    return results


@registry.add("utils:field:refresh")
@registry.add("utils:field:reload")
async def load_field_replace(
    response: UtilsResponse, ctx: dict[str, Any]
) -> None:
    await _load_replace(response, ctx, "field_replace_loader")


@registry.add("utils:reservoir:refresh")
@registry.add("utils:reservoir:reload")
async def load_reservoir_replace(
    response: UtilsResponse, ctx: dict[str, Any]
) -> None:
    await _load_replace(response, ctx, "reservoir_replace_loader")


@registry.add("utils:layer:refresh")
@registry.add("utils:layer:reload")
async def load_layer_replace(
    response: UtilsResponse, ctx: dict[str, Any]
) -> None:
    await _load_replace(response, ctx, "layer_replace_loader")


@registry.add("utils:gtm:refresh")
@registry.add("utils:gtm:reload")
async def load_gtm_replace(
    response: UtilsResponse, ctx: dict[str, Any]
) -> None:
    await _load_replace(response, ctx, "gtm_replace_loader")


async def _load_replace(
    response: UtilsResponse, ctx: dict[str, Any], loader: str
) -> None:
    wc = get_context(ctx)
    path = wc.upload(response.job, response.task.file)
    async with wc.local_dao(file_path=path) as holder:
        replacer = getattr(holder, loader)
        await getattr(replacer, response.task.mode)()
    await initialize_mapper(wc.provider)
