from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeVar

from app.infrastructure.db.dao.complex.loaders.base import (
    BaseLoader,
    DestinationDAO,
)
from app.infrastructure.db.dao.sql.ofm.base import BaseDAO

SourceDAO = TypeVar(
    "SourceDAO", bound=BaseDAO, covariant=True, contravariant=False
)


@dataclass
class OfmLoader(BaseLoader[SourceDAO, DestinationDAO]):
    normalizer: Callable[[Any], Any]

    async def refresh(self, **params) -> None:
        objs = [
            self.normalizer(obj)
            for obj in await self.src.get_by_params(**params)
        ]
        await self.dst.refresh(objs)
        await self.commit()

    async def reload(self, **params) -> None:
        objs = [
            self.normalizer(obj)
            for obj in await self.src.get_by_params(**params)
        ]
        await self.dst.reload(objs)
        await self.commit()
