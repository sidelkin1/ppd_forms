from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any, cast

import pandas as pd
from arq import ArqRedis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session, sessionmaker

from app.core.models.enums import ExcelTableName, OfmTableName, UtilsTableName
from app.infrastructure.db.dao.complex.reporters.well_test import (
    WellTestHistoryReporter,
)
from app.infrastructure.db.dao.sql import ofm as ofm_dao
from app.infrastructure.db.dao.sql import reporters as db_reporters
from app.infrastructure.db.mappers import ReplaceMappers
from app.infrastructure.files.dao.excel.base import AbstractBaseDAO
from app.infrastructure.wiring import ReporterFactory, SourceFactory
from tests.mocks.excel_dao import (
    InjWellDatabaseMock,
    NeighborhoodMock,
    NewStrategyInjMock,
    NewStrategyOilMock,
)
from tests.mocks.loaders import SpyLoaderMock
from tests.mocks.ofm_dao import MonthlyReportMock, WellProfileMock
from tests.mocks.reporters import (
    BrokenWellTestHistoryMock,
    FnvMock,
    LocalWellTestMock,
    OfmIsobarMock,
    OfmWellTestMock,
    OppPerYearMock,
    OwcRespMock,
)
from tests.mocks.uneft import FieldListMock, ReservoirListMock, WellListMock


@dataclass(frozen=True, slots=True)
class OwcRespFlags:
    empty_depths: bool = False
    empty_rates: bool = False
    empty_water_compressibility: bool = False
    empty_optional: bool = False
    missing_bottom_perf: bool = False
    empty_frac: bool = False


class SourceFactoryMock(SourceFactory):
    def excel(
        self, table: ExcelTableName, file: Path, delimiter: str
    ) -> AbstractBaseDAO[Any]:
        match table:
            case ExcelTableName.ns_ppd:
                return NewStrategyInjMock(file, delimiter)
            case ExcelTableName.ns_oil:
                return NewStrategyOilMock(file)
            case ExcelTableName.inj_db:
                return InjWellDatabaseMock(file)
            case ExcelTableName.neighbs:
                return NeighborhoodMock(file)
            case ExcelTableName.gdis:
                return super().excel(table, file, delimiter)

    def ofm(
        self, table: OfmTableName, session: Session
    ) -> ofm_dao.BaseDAO[Any]:
        match table:
            case OfmTableName.report:
                return MonthlyReportMock(session)
            case OfmTableName.profile:
                return WellProfileMock(session)

    def field_list(
        self, session: Session, redis: ArqRedis, expires: timedelta
    ) -> ofm_dao.FieldListDAO:
        return FieldListMock(session)

    def reservoir_list(
        self, session: Session, redis: ArqRedis, expires: timedelta
    ) -> ofm_dao.ReservoirListDAO:
        return ReservoirListMock(session)

    def well_list(
        self, session: Session, redis: ArqRedis, expires: timedelta
    ) -> ofm_dao.WellListDAO:
        return WellListMock(session)


class ReporterFactoryMock(ReporterFactory):
    def __init__(
        self,
        *,
        local_pool: async_sessionmaker[AsyncSession] | None = None,
        ofm_pool: sessionmaker[Session] | None = None,
        owc_resp_flags: OwcRespFlags | None = None,
    ) -> None:
        super().__init__(local_pool=local_pool, ofm_pool=ofm_pool)
        self._owc_resp_flags = owc_resp_flags or OwcRespFlags()

    def opp_per_year(self) -> db_reporters.OppPerYearReporter:
        return OppPerYearMock(self._ofm_pool)

    def fnv(self) -> db_reporters.FnvReporter:
        return FnvMock(self._ofm_pool)

    def owc_resp(self) -> db_reporters.OwcRespReporter:
        f = self._owc_resp_flags
        return OwcRespMock(
            self._ofm_pool,
            empty_depths=f.empty_depths,
            empty_rates=f.empty_rates,
            empty_water_compressibility=f.empty_water_compressibility,
            empty_optional=f.empty_optional,
            missing_bottom_perf=f.missing_bottom_perf,
            empty_frac=f.empty_frac,
        )

    def ofm_well_test(self) -> db_reporters.OfmWellTestReporter:
        return OfmWellTestMock(self._ofm_pool)

    def ofm_isobar(self) -> db_reporters.OfmIsobarReporter:
        return OfmIsobarMock(self._ofm_pool)


class LoaderFactoryMock:
    """Мок фабрики загрузчиков с журналом созданных загрузчиков."""

    def __init__(self, loader: SpyLoaderMock) -> None:
        self._loader = loader
        self.created: list[tuple[str, tuple[Any, ...]]] = []

    def excel(
        self,
        table: ExcelTableName,
        file: Path,
        delimiter: str,
        mappers: ReplaceMappers,
    ) -> SpyLoaderMock:
        self.created.append(("excel", (table, file, delimiter, mappers)))
        return self._loader

    def ofm(
        self,
        table: OfmTableName,
        ofm_session: Any,
        mappers: ReplaceMappers,
    ) -> SpyLoaderMock:
        self.created.append(("ofm", (table, ofm_session, mappers)))
        return self._loader

    def replace(
        self, table: UtilsTableName, file: Path, delimiter: str = ","
    ) -> SpyLoaderMock:
        self.created.append(("replace", (table, file, delimiter)))
        return self._loader


class SharedOwcRespFactoryMock(ReporterFactoryMock):
    """Репортер ``owc_resp`` в одном экземпляре на фабрику.

    Счётчик вызовов ``read_all`` держится на общем экземпляре.
    """

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._owc_resp_reporter: OwcRespMock | None = None

    def owc_resp(self) -> OwcRespMock:
        if self._owc_resp_reporter is None:
            self._owc_resp_reporter = cast(OwcRespMock, super().owc_resp())
        return self._owc_resp_reporter


class BrokenHistoryFactoryMock(ReporterFactoryMock):
    """Фабрика с падающей историей ГДИС — для проверки fail-fast."""

    def well_test_history(
        self, mappers: ReplaceMappers
    ) -> WellTestHistoryReporter:
        return BrokenWellTestHistoryMock(
            history=super().local_well_test(),
            ofm=super().ofm_well_test(),
            mappers=mappers,
        )


class WellTestHistoryFactoryMock(ReporterFactory):
    """Фабрика только с БД-зависимостями ГДИС — без файловых параметров."""

    def local_well_test(self) -> LocalWellTestMock:
        return LocalWellTestMock(pd.DataFrame())

    def ofm_well_test(self) -> OfmWellTestMock:
        return OfmWellTestMock()
