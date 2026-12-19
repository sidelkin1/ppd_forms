from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.core.models.enums import (
    ExcelTableName,
    InitTable,
    OfmTableName,
    UtilsTableName,
)
from app.infrastructure.db.dao import local
from app.infrastructure.db.dao.complex import initializers, loaders
from app.infrastructure.db.dao.complex.loaders.ofm_loader import OfmLoader
from app.infrastructure.wiring.sources import SourceFactory

_EXCEL_MAP: dict[
    ExcelTableName,
    tuple[
        type[loaders.BaseLoader[Any, Any]],
        Callable[[AsyncSession], local.BaseDAO[Any, Any]],
    ],
] = {
    ExcelTableName.ns_ppd: (
        loaders.NewStrategyInjLoader,
        local.NewStrategyInjDAO,
    ),
    ExcelTableName.ns_oil: (
        loaders.NewStrategyOilLoader,
        local.NewStrategyOilDAO,
    ),
    ExcelTableName.inj_db: (
        loaders.InjWellDatabaseLoader,
        local.InjWellDatabaseDAO,
    ),
    ExcelTableName.neighbs: (
        loaders.NeighborhoodLoader,
        local.NeighborhoodDAO,
    ),
    ExcelTableName.gdis: (
        loaders.WellTestLoader,
        local.WellTestDAO,
    ),
}

_REPLACE_MAP: dict[
    UtilsTableName,
    tuple[
        type[loaders.BaseLoader[Any, Any]],
        Callable[[AsyncSession], local.BaseDAO[Any, Any]],
    ],
] = {
    UtilsTableName.field: (
        loaders.FieldReplaceLoader,
        local.FieldReplaceDAO,
    ),
    UtilsTableName.reservoir: (
        loaders.ReservoirReplaceLoader,
        local.ReservoirReplaceDAO,
    ),
    UtilsTableName.layer: (
        loaders.LayerReplaceLoader,
        local.LayerReplaceDAO,
    ),
    UtilsTableName.gtm: (
        loaders.GtmReplaceLoader,
        local.GtmReplaceDAO,
    ),
}

_OFM_MAP: dict[
    OfmTableName,
    tuple[
        type[OfmLoader[Any, Any]],
        Callable[[AsyncSession], local.BaseDAO[Any, Any]],
    ],
] = {
    OfmTableName.report: (
        loaders.MonthlyReportLoader,
        local.MonthlyReportDAO,
    ),
    OfmTableName.profile: (
        loaders.WellProfileLoader,
        local.WellProfileDAO,
    ),
}

_INIT_MAP: dict[
    InitTable,
    tuple[
        type[initializers.BaseInitializer[Any, Any]],
        Callable[[AsyncSession], local.BaseDAO[Any, Any]],
    ],
] = {
    InitTable.field_replace: (
        initializers.FieldReplaceInitializer,
        local.FieldReplaceDAO,
    ),
    InitTable.reservoir_replace: (
        initializers.ReservoirReplaceInitializer,
        local.ReservoirReplaceDAO,
    ),
    InitTable.layer_replace: (
        initializers.LayerReplaceInitializer,
        local.LayerReplaceDAO,
    ),
    InitTable.gtm_replace: (
        initializers.GtmReplaceInitializer,
        local.GtmReplaceDAO,
    ),
    InitTable.monthly_report: (
        initializers.MonthlyReportInitializer,
        local.MonthlyReportDAO,
    ),
    InitTable.well_profile: (
        initializers.WellProfileInitializer,
        local.WellProfileDAO,
    ),
    InitTable.inj_well_database: (
        initializers.InjWellDatabaseInitializer,
        local.InjWellDatabaseDAO,
    ),
    InitTable.neighborhood: (
        initializers.NeighborhoodInitializer,
        local.NeighborhoodDAO,
    ),
    InitTable.new_strategy_inj: (
        initializers.NewStrategyInjInitializer,
        local.NewStrategyInjDAO,
    ),
    InitTable.new_strategy_oil: (
        initializers.NewStrategyOilInitializer,
        local.NewStrategyOilDAO,
    ),
    InitTable.well_test: (
        initializers.WellTestInitializer,
        local.WellTestDAO,
    ),
}


class LoaderFactory:
    def __init__(self, session: AsyncSession, sources: SourceFactory) -> None:
        self._session = session
        self._sources = sources

    def excel(
        self, table: ExcelTableName, file: Path, delimiter: str
    ) -> loaders.BaseLoader[Any, Any]:
        loader_cls, dst_cls = _EXCEL_MAP[table]
        return loader_cls(
            self._sources.excel(table, file, delimiter),
            dst_cls(self._session),
        )

    def replace(
        self, table: UtilsTableName, file: Path
    ) -> loaders.BaseLoader[Any, Any]:
        loader_cls, dst_cls = _REPLACE_MAP[table]
        return loader_cls(
            self._sources.replace_csv(table, file),
            dst_cls(self._session),
        )

    def ofm(
        self, table: OfmTableName, ofm_session: Session
    ) -> OfmLoader[Any, Any]:
        loader_cls, dst_cls = _OFM_MAP[table]
        return loader_cls(
            self._sources.ofm(table, ofm_session),
            dst_cls(self._session),
        )

    def initializer(
        self, table: InitTable, file: Path
    ) -> initializers.BaseInitializer[Any, Any]:
        init_cls, dst_cls = _INIT_MAP[table]
        return init_cls(
            self._sources.csv(table, file),
            dst_cls(self._session),
        )
