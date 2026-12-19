import asyncio
from typing import Any, cast

import pytest
from arq.worker import Function, func

from app.core.models.dto import (
    BaseResponse,
    FieldsResponse,
    ReservoirsResponse,
    TaskBase,
)
from app.core.services.uneft import uneft_fields, uneft_reservoirs
from tests.mocks.factories import SourceFactoryMock


@pytest.fixture
def work_ok() -> Function:
    async def perform_work(
        ctx: dict[str, Any],
        response: BaseResponse[TaskBase],
        log_ctx: dict[str, Any],
    ) -> str:
        return "OK!"

    return func(perform_work, name="perform_work")


@pytest.fixture
def work_error() -> Function:
    async def perform_work(
        ctx: dict[str, Any],
        response: BaseResponse[TaskBase],
        log_ctx: dict[str, Any],
    ) -> None:
        raise ValueError("Error!")

    return func(perform_work, name="perform_work")


@pytest.fixture
def work_long() -> Function:
    async def perform_work(
        ctx: dict[str, Any],
        response: BaseResponse[TaskBase],
        log_ctx: dict[str, Any],
    ) -> None:
        await asyncio.sleep(3600)

    return func(perform_work, name="perform_work")


@pytest.fixture
def work_uneft() -> Function:
    dao = SourceFactoryMock().uneft(None, None, None)  # type: ignore[arg-type]

    async def perform_work(
        ctx: dict[str, Any],
        response: FieldsResponse | ReservoirsResponse,
        log_ctx: dict[str, Any],
    ) -> Any:
        match response.task.route_url:
            case "uneft:fields":
                response = cast(FieldsResponse, response)
                return await uneft_fields(
                    response.task.stock, response.task.field_id, dao
                )
            case "uneft:reservoirs":
                response = cast(ReservoirsResponse, response)
                return await uneft_reservoirs(response.task.field_id, dao)
        raise ValueError("Unknown job!")

    return func(perform_work, name="perform_work")
