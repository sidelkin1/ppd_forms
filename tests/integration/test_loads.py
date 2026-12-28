import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.dto import RegexReplaceDB
from app.core.models.enums import ExcelTableName, OfmTableName, UtilsTableName
from app.infrastructure.db.dao import local
from app.infrastructure.db.mappers import ReplaceMappers
from app.infrastructure.wiring import LoaderFactory, load_mappers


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
    mappers: ReplaceMappers,
    table: ExcelTableName | OfmTableName,
    dao_cls: Callable[[AsyncSession], local.MainTableDAO[Any, Any]],
    init_count: int,
):
    try:
        dao = dao_cls(session)
        loader: Any = (
            loaders.excel(table, Path("dummy.xlsx"), ",", mappers)
            if isinstance(table, ExcelTableName)
            else loaders.ofm(table, None, mappers)  # type: ignore[arg-type]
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


@pytest.mark.asyncio(scope="session")
async def test_load_uses_fresh_mappers_after_replace_update(
    session: AsyncSession,
    loaders: LoaderFactory,
) -> None:
    """Обновление таблицы замен сразу подхватывается следующей загрузкой."""
    field_dao = local.FieldReplaceDAO(session)
    inj_dao = local.InjWellDatabaseDAO(session)
    orig_fields = await field_dao.get_all()
    orig_inj = await inj_dao.get_all()

    try:
        await field_dao.refresh(
            [RegexReplaceDB(group="F2", pattern="F2", replace="F2_MAPPED")]
        )
        await field_dao.commit()

        fresh_mappers = await load_mappers(session, ",")
        loader = loaders.excel(
            ExcelTableName.inj_db, Path("dummy.xlsx"), ",", fresh_mappers
        )
        await loader.reload()

        rows = await inj_dao.get_all()
        assert [(row.field, row.well) for row in rows] == [
            ("F2_MAPPED", "W100")
        ]
    finally:
        await session.rollback()
        await field_dao.reload(orig_fields)
        await inj_dao.reload(orig_inj)
        await session.commit()


@pytest.mark.asyncio(scope="session")
@pytest.mark.parametrize("mode", ["reload", "refresh"])
async def test_load_replace_rejects_invalid_regex_without_committing(
    tmp_path: Path,
    session: AsyncSession,
    loaders: LoaderFactory,
    mode: str,
) -> None:
    """Битый regex в таблице замен отклоняется до коммита."""
    field_dao = local.FieldReplaceDAO(session)
    orig_fields = await field_dao.get_all()
    bad_csv = tmp_path / "bad_fields.csv"
    bad_csv.write_text(
        "group,pattern,replace\nBAD_GROUP,(unclosed,Broken\n",
        encoding="utf-8",
    )

    loader = loaders.replace(UtilsTableName.field, bad_csv, ",")
    with pytest.raises(re.error):
        await getattr(loader, mode)()

    await session.rollback()
    assert await field_dao.get_all() == orig_fields
