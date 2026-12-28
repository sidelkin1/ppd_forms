from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeVar

from app.infrastructure.db.dao.complex.loaders.base import (
    BaseLoader,
    DestinationDAO,
)
from app.infrastructure.files.dao.excel.base import AbstractBaseDAO

SourceDAO = TypeVar(
    "SourceDAO", bound=AbstractBaseDAO, covariant=True, contravariant=False
)


@dataclass
class ExcelLoader(BaseLoader[SourceDAO, DestinationDAO]):
    normalizer: Callable[[Any], Any]

    async def refresh(self) -> None:
        objs = [self.normalizer(obj) for obj in await self.src.get_all()]
        await self.dst.refresh(objs)
        await self.commit()

    async def reload(self) -> None:
        objs = [self.normalizer(obj) for obj in await self.src.get_all()]
        await self.dst.reload(objs)
        await self.commit()
