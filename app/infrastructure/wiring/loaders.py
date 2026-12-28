from collections.abc import Callable
from functools import partial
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
from app.infrastructure.db.dao.complex.loaders.csv_loader import CsvLoader
from app.infrastructure.db.dao.complex.loaders.excel_loader import ExcelLoader
from app.infrastructure.db.dao.complex.loaders.ofm_loader import OfmLoader
from app.infrastructure.db.mappers import ReplaceMappers, normalizers
from app.infrastructure.wiring.mappers import load_mappers
from app.infrastructure.wiring.sources import SourceFactory

_Normalizer = Callable[[Any, ReplaceMappers], Any]

_EXCEL_MAP: dict[
    ExcelTableName,
    tuple[
        type[ExcelLoader[Any, Any]],
        Callable[[AsyncSession], local.BaseDAO[Any, Any]],
        _Normalizer,
    ],
] = {
    ExcelTableName.ns_ppd: (
        loaders.NewStrategyInjLoader,
        local.NewStrategyInjDAO,
        normalizers.normalize_new_strategy_inj,
    ),
    ExcelTableName.ns_oil: (
        loaders.NewStrategyOilLoader,
        local.NewStrategyOilDAO,
        normalizers.normalize_new_strategy_oil,
    ),
    ExcelTableName.inj_db: (
        loaders.InjWellDatabaseLoader,
        local.InjWellDatabaseDAO,
        normalizers.normalize_inj_well_database,
    ),
    ExcelTableName.neighbs: (
        loaders.NeighborhoodLoader,
        local.NeighborhoodDAO,
        normalizers.normalize_neighborhood,
    ),
    ExcelTableName.gdis: (
        loaders.WellTestLoader,
        local.WellTestDAO,
        normalizers.normalize_well_test,
    ),
}

_REPLACE_MAP: dict[
    UtilsTableName,
    tuple[
        type[CsvLoader[Any, Any]],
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
        _Normalizer,
    ],
] = {
    OfmTableName.report: (
        loaders.MonthlyReportLoader,
        local.MonthlyReportDAO,
        normalizers.normalize_monthly_report,
    ),
    OfmTableName.profile: (
        loaders.WellProfileLoader,
        local.WellProfileDAO,
        normalizers.normalize_well_profile,
    ),
}

_REPLACE_INIT_MAP: dict[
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
}

_DATA_INIT_MAP: dict[
    InitTable,
    tuple[
        type[initializers.BaseInitializer[Any, Any]],
        Callable[[AsyncSession], local.BaseDAO[Any, Any]],
        _Normalizer,
    ],
] = {
    InitTable.monthly_report: (
        initializers.MonthlyReportInitializer,
        local.MonthlyReportDAO,
        normalizers.normalize_monthly_report,
    ),
    InitTable.well_profile: (
        initializers.WellProfileInitializer,
        local.WellProfileDAO,
        normalizers.normalize_well_profile,
    ),
    InitTable.inj_well_database: (
        initializers.InjWellDatabaseInitializer,
        local.InjWellDatabaseDAO,
        normalizers.normalize_inj_well_database,
    ),
    InitTable.neighborhood: (
        initializers.NeighborhoodInitializer,
        local.NeighborhoodDAO,
        normalizers.normalize_neighborhood,
    ),
    InitTable.new_strategy_inj: (
        initializers.NewStrategyInjInitializer,
        local.NewStrategyInjDAO,
        normalizers.normalize_new_strategy_inj,
    ),
    InitTable.new_strategy_oil: (
        initializers.NewStrategyOilInitializer,
        local.NewStrategyOilDAO,
        normalizers.normalize_new_strategy_oil,
    ),
    InitTable.well_test: (
        initializers.WellTestInitializer,
        local.WellTestDAO,
        normalizers.normalize_well_test,
    ),
}


class LoaderFactory:
    def __init__(self, session: AsyncSession, sources: SourceFactory) -> None:
        self._session = session
        self._sources = sources

    def excel(
        self,
        table: ExcelTableName,
        file: Path,
        delimiter: str,
        mappers: ReplaceMappers,
    ) -> loaders.BaseLoader[Any, Any]:
        loader_cls, dst_cls, norm = _EXCEL_MAP[table]
        return loader_cls(
            self._sources.excel(table, file, delimiter),
            dst_cls(self._session),
            partial(norm, mappers=mappers),
        )

    def replace(
        self, table: UtilsTableName, file: Path, delimiter: str = ","
    ) -> CsvLoader[Any, Any]:
        loader_cls, dst_cls = _REPLACE_MAP[table]
        return loader_cls(
            self._sources.replace_csv(table, file),
            dst_cls(self._session),
            validate=partial(load_mappers, self._session, delimiter),
        )

    def ofm(
        self,
        table: OfmTableName,
        ofm_session: Session,
        mappers: ReplaceMappers,
    ) -> OfmLoader[Any, Any]:
        loader_cls, dst_cls, norm = _OFM_MAP[table]
        return loader_cls(
            self._sources.ofm(table, ofm_session),
            dst_cls(self._session),
            partial(norm, mappers=mappers),
        )

    def replace_initializer(
        self, table: InitTable, file: Path
    ) -> initializers.BaseInitializer[Any, Any]:
        init_cls, dst_cls = _REPLACE_INIT_MAP[table]
        return init_cls(
            self._sources.csv(table, file),
            dst_cls(self._session),
            normalizers.identity,
        )

    def data_initializer(
        self, table: InitTable, file: Path, mappers: ReplaceMappers
    ) -> initializers.BaseInitializer[Any, Any]:
        init_cls, dst_cls, norm = _DATA_INIT_MAP[table]
        return init_cls(
            self._sources.csv(table, file),
            dst_cls(self._session),
            partial(norm, mappers=mappers),
        )
