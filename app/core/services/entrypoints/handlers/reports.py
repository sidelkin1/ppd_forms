from typing import Any

from app.core.config.main import get_mmb_settings, get_well_test_defaults
from app.core.models.dto import (
    CompensationResponse,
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
    WellTestResponse,
)
from app.core.models.enums import LossMode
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
from app.core.utils.concurrency_limit import concurrency_limit

_INJ_LOSS_ROUTES = tuple(f"report:inj_loss:{mode.value}" for mode in LossMode)
_OIL_LOSS_ROUTES = tuple(f"report:oil_loss:{mode.value}" for mode in LossMode)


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


async def create_inj_loss_report(
    response: InjLossResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await inj_loss_report(
        response.task,
        wc.result_dir(response.job),
        InjLossDeps(
            dao=wc.reporters.inj_loss(response.task.mode),
            pool=wc.pool,
            delimiter=wc.app_config.delimiter,
        ),
    )


async def create_oil_loss_report(
    response: OilLossResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await oil_loss_report(
        response.task,
        wc.result_dir(response.job),
        OilLossDeps(
            dao=wc.reporters.oil_loss(response.task.mode),
            pool=wc.pool,
        ),
    )


async def create_opp_per_year_report(
    response: OppPerYearResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await opp_per_year_report(
        response.task,
        wc.result_dir(response.job),
        OppPerYearDeps(dao=wc.reporters.opp_per_year(), pool=wc.pool),
    )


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


async def create_compensation_report(
    response: CompensationResponse, ctx: dict[str, Any]
) -> None:
    wc = get_context(ctx)
    await compensation_report(
        response.task,
        wc.result_dir(response.job),
        wc.reporters.compensation(),
    )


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


def register(registry: WorkRegistry) -> None:
    registry.add("report:profile")(create_profile_report)
    registry.add_many(_INJ_LOSS_ROUTES)(create_inj_loss_report)
    registry.add_many(_OIL_LOSS_ROUTES)(create_oil_loss_report)
    registry.add("report:opp_per_year")(create_opp_per_year_report)
    registry.add("report:matrix")(create_matrix_report)
    registry.add("report:isobar")(create_isobar_report)
    registry.add("report:fnv")(create_fnv_report)
    registry.add("report:matbal")(create_matbal_report)
    registry.add("report:prolong")(create_prolong_report)
    registry.add("report:mmb")(create_mmb_report)
    registry.add("report:compensation")(create_compensation_report)
    registry.add("report:well_test")(create_well_test_report)
    registry.add("report:owc_resp")(create_owc_resp_report)
