import logging
from datetime import date
from typing import Any

from arq import Retry
from colorama import Fore
from dateutil.relativedelta import relativedelta

from app.core.models.enums import OfmTableName
from app.core.services.entrypoints.context import get_context

logger = logging.getLogger(__name__)


async def _refresh_table(
    label: str,
    table: OfmTableName,
    date_from: date,
    date_to: date,
    ctx: dict[str, Any],
) -> None:
    if ctx["job_try"] == 1:
        logger.info(
            "Refreshing %s%s%s",
            Fore.YELLOW,
            label,
            Fore.RESET,
            extra={"date_from": date_from, "date_to": date_to},
        )
    try:
        wc = get_context(ctx)
        with wc.provider.ofm_session() as ofm_session:
            mappers = await wc.load_mappers()
            async with wc.provider.local_session() as local_session:
                loader = wc.loaders(local_session).ofm(
                    table, ofm_session, mappers
                )
                await loader.refresh(date_from=date_from, date_to=date_to)
    except Exception as error:
        logger.error(
            "%s%s%s refreshing failed",
            Fore.YELLOW,
            label,
            Fore.RESET,
            exc_info=error,
        )
        defer = ctx["job_try"] * 2
        logger.info(
            "Retrying refreshing %s%s%s in %ss",
            Fore.YELLOW,
            label,
            Fore.RESET,
            defer,
        )
        raise Retry(defer=defer)
    logger.info("%s%s%s was refreshed", Fore.YELLOW, label, Fore.RESET)


async def cron_refresh_mer(ctx: dict[str, Any]) -> None:
    date_from = date_to = date.today().replace(day=1) - relativedelta(months=1)
    await _refresh_table("MER", OfmTableName.report, date_from, date_to, ctx)


async def cron_refresh_opp(ctx: dict[str, Any]) -> None:
    date_from = date.today() - relativedelta(months=2)
    date_to = date.today()
    await _refresh_table("OPP", OfmTableName.profile, date_from, date_to, ctx)
