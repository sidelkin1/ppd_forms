import asyncio
import logging

from fastapi_pagination.utils import disable_installed_extensions_check

from app.infrastructure.log.config.main import get_log_settings
from app.infrastructure.log.main import configure_logging
from app.main import init_api, run_api

disable_installed_extensions_check()

logger = logging.getLogger(__name__)


async def main() -> None:
    log_config = get_log_settings()
    configure_logging(log_config)
    logger.info("Launch app")
    app = init_api()
    await run_api(app, log_config.log_level)


if __name__ == "__main__":
    asyncio.run(main())
