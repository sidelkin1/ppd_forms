import asyncio
from typing import Generic, TypeVar

from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.sql.expression import CompoundSelect, Select

Model = TypeVar("Model", bound=BaseModel, covariant=True, contravariant=False)


class BaseDAO(Generic[Model]):
    def __init__(
        self,
        model: type[Model],
        queryset: Select | CompoundSelect,
        session: Session,
    ) -> None:
        self.model = model
        self.queryset = queryset
        self.session = session

    async def get_by_params(self, **params) -> list[Model]:
        rows = await asyncio.to_thread(
            lambda: self.session.execute(self.queryset, params).all()
        )
        return [self.model.model_validate(row) for row in rows]
