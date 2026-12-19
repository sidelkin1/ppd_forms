from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.enums import ExcelTableName, OfmTableName
from app.infrastructure.db.dao import local
from app.infrastructure.wiring import LoaderFactory


@pytest.mark.parametrize(
    ("table", "dao_cls", "init_count"),
    [
        (ExcelTableName.ns_ppd, local.NewStrategyInjDAO, 2),
        (ExcelTableName.ns_oil, local.NewStrategyOilDAO, 3),
        (ExcelTableName.inj_db, local.InjWellDatabaseDAO, 2),
        (ExcelTableName.neighbs, local.NeighborhoodDAO, 4),
        (OfmTableName.profile, local.WellProfileDAO, 7),
        (OfmTableName.report, local.MonthlyReportDAO, 23),
    ],
)
@pytest.mark.asyncio(scope="session")
async def test_loads(
    session: AsyncSession,
    loaders: LoaderFactory,
    table: ExcelTableName | OfmTableName,
    dao_cls: Callable[[AsyncSession], local.MainTableDAO[Any, Any]],
    init_count: int,
):
    try:
        dao = dao_cls(session)
        loader: Any = (
            loaders.excel(table, Path("dummy.xlsx"), ",")
            if isinstance(table, ExcelTableName)
            else loaders.ofm(table, None)  # type: ignore[arg-type]
        )
        objs = await dao.get_all()
        count = await dao.count()
        assert count == init_count
        await loader.refresh()
        count = await dao.count()
        assert count == init_count + 1
        await loader.reload()
        count = await dao.count()
        assert count == 1
        await dao.reload(objs)
        await dao.commit()
        count = await dao.count()
        assert count == init_count
    except NotImplementedError:
        pytest.skip("Not implemented")
