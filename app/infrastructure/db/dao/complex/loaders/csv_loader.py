from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, TypeVar

from app.infrastructure.db.dao.complex.loaders.base import (
    BaseLoader,
    DestinationDAO,
)
from app.infrastructure.files.dao.csv.base import BaseDAO as CsvDAO

SourceDAO = TypeVar(
    "SourceDAO", bound=CsvDAO, covariant=True, contravariant=False
)


@dataclass
class CsvLoader(BaseLoader[SourceDAO, DestinationDAO]):
    validate: Callable[[], Awaitable[Any]] | None = None

    async def refresh(self) -> None:
        objs = await self.src.get_all()
        await self.dst.refresh(objs)
        if self.validate is not None:
            await self.validate()
        await self.commit()

    async def reload(self) -> None:
        objs = await self.src.get_all()
        await self.dst.reload(objs)
        if self.validate is not None:
            await self.validate()
        await self.commit()
