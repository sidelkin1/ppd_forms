from typing import Any

from app.infrastructure.db.dao.complex.initializers import BaseInitializer


async def initialize(initializer: BaseInitializer[Any, Any]) -> None:
    await initializer.initialize()
    await initializer.commit()
