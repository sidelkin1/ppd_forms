from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

from arq import ArqRedis
from sqlalchemy.orm import Session

from app.core.models.enums import (
    ExcelTableName,
    InitTable,
    OfmTableName,
    UtilsTableName,
)
from app.infrastructure.db.dao.complex import uneft as uneft_dao
from app.infrastructure.db.dao.sql import ofm as ofm_dao
from app.infrastructure.files.dao import csv as csv_dao
from app.infrastructure.files.dao import excel as excel_dao
from app.infrastructure.files.dao.excel.base import AbstractBaseDAO

_CSV_BY_INIT: dict[InitTable, Callable[[Path], csv_dao.BaseDAO[Any]]] = {
    InitTable.field_replace: csv_dao.FieldReplaceDAO,
    InitTable.reservoir_replace: csv_dao.ReservoirReplaceDAO,
    InitTable.layer_replace: csv_dao.LayerReplaceDAO,
    InitTable.gtm_replace: csv_dao.GtmReplaceDAO,
    InitTable.monthly_report: csv_dao.MonthlyReportDAO,
    InitTable.well_profile: csv_dao.WellProfileDAO,
    InitTable.inj_well_database: csv_dao.InjWellDatabaseDAO,
    InitTable.neighborhood: csv_dao.NeighborhoodDAO,
    InitTable.new_strategy_inj: csv_dao.NewStrategyInjDAO,
    InitTable.new_strategy_oil: csv_dao.NewStrategyOilDAO,
    InitTable.well_test: csv_dao.WellTestDAO,
}

_CSV_BY_REPLACE: dict[
    UtilsTableName, Callable[[Path], csv_dao.BaseDAO[Any]]
] = {
    UtilsTableName.field: csv_dao.FieldReplaceDAO,
    UtilsTableName.reservoir: csv_dao.ReservoirReplaceDAO,
    UtilsTableName.layer: csv_dao.LayerReplaceDAO,
    UtilsTableName.gtm: csv_dao.GtmReplaceDAO,
}

_OFM_BY_TABLE: dict[
    OfmTableName, Callable[[Session], ofm_dao.BaseDAO[Any]]
] = {
    OfmTableName.report: ofm_dao.MonthlyReportDAO,
    OfmTableName.profile: ofm_dao.WellProfileDAO,
}


class SourceFactory:
    def excel(
        self, table: ExcelTableName, file: Path, delimiter: str
    ) -> AbstractBaseDAO[Any]:
        match table:
            case ExcelTableName.ns_ppd:
                return excel_dao.NewStrategyInjDAO(file, delimiter)
            case ExcelTableName.ns_oil:
                return excel_dao.NewStrategyOilDAO(file)
            case ExcelTableName.inj_db:
                return excel_dao.InjWellDatabaseDAO(file)
            case ExcelTableName.neighbs:
                return excel_dao.NeighborhoodDAO(file)
            case ExcelTableName.gdis:
                return excel_dao.WellTestDAO(file)

    def csv(self, table: InitTable, file: Path) -> csv_dao.BaseDAO[Any]:
        return _CSV_BY_INIT[table](file)

    def replace_csv(
        self, table: UtilsTableName, file: Path
    ) -> csv_dao.BaseDAO[Any]:
        return _CSV_BY_REPLACE[table](file)

    def ofm(
        self, table: OfmTableName, session: Session
    ) -> ofm_dao.BaseDAO[Any]:
        return _OFM_BY_TABLE[table](session)

    def field_list(
        self, session: Session, redis: ArqRedis, expires: timedelta
    ) -> ofm_dao.FieldListDAO:
        return ofm_dao.FieldListDAO(session, redis, expires)

    def reservoir_list(
        self, session: Session, redis: ArqRedis, expires: timedelta
    ) -> ofm_dao.ReservoirListDAO:
        return ofm_dao.ReservoirListDAO(session, redis, expires)

    def well_list(
        self, session: Session, redis: ArqRedis, expires: timedelta
    ) -> ofm_dao.WellListDAO:
        return ofm_dao.WellListDAO(session, redis, expires)

    def uneft(
        self, session: Session, redis: ArqRedis, expires: timedelta
    ) -> uneft_dao.UneftDAO:
        return uneft_dao.UneftDAO(
            self.field_list(session, redis, expires),
            self.reservoir_list(session, redis, expires),
            self.well_list(session, redis, expires),
        )

    def prolong_expected(self, file: Path) -> excel_dao.ProlongExpectedDAO:
        return excel_dao.ProlongExpectedDAO(file)
