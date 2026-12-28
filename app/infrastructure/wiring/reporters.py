from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session, sessionmaker

from app.core.models.enums import LossMode
from app.infrastructure.db.dao.complex import reporters as complex_reporters
from app.infrastructure.db.dao.sql import reporters as db_reporters
from app.infrastructure.db.mappers import ReplaceMappers
from app.infrastructure.files.dao import reporters as file_reporters
from app.infrastructure.wiring.exceptions import OfmUnavailableError


class ReporterFactory:
    def __init__(
        self,
        *,
        local_pool: async_sessionmaker[AsyncSession] | None = None,
        ofm_pool: sessionmaker[Session] | None = None,
    ) -> None:
        self._local_pool = local_pool
        self._ofm_pool = ofm_pool

    def _local(self) -> async_sessionmaker[AsyncSession]:
        if self._local_pool is None:
            raise RuntimeError("Локальная БД недоступна")
        return self._local_pool

    def _ofm(self) -> sessionmaker[Session]:
        if self._ofm_pool is None:
            raise OfmUnavailableError("OFM недоступен")
        return self._ofm_pool

    def profile(self) -> db_reporters.WellProfileReporter:
        return db_reporters.WellProfileReporter(self._local())

    def inj_loss(
        self, mode: LossMode
    ) -> (
        db_reporters.FirstRateInjLossReporter
        | db_reporters.MaxRateInjLossReporter
    ):
        match mode:
            case LossMode.first_rate:
                return db_reporters.FirstRateInjLossReporter(self._local())
            case LossMode.max_rate:
                return db_reporters.MaxRateInjLossReporter(self._local())

    def oil_loss(
        self, mode: LossMode
    ) -> (
        db_reporters.FirstRateOilLossReporter
        | db_reporters.MaxRateOilLossReporter
    ):
        match mode:
            case LossMode.first_rate:
                return db_reporters.FirstRateOilLossReporter(self._local())
            case LossMode.max_rate:
                return db_reporters.MaxRateOilLossReporter(self._local())

    def opp_per_year(self) -> db_reporters.OppPerYearReporter:
        return db_reporters.OppPerYearReporter(self._ofm())

    def matrix(
        self,
        upload_dir: Path,
        wells: str | None,
        mappers: ReplaceMappers,
    ) -> complex_reporters.MatrixReporter:
        return complex_reporters.MatrixReporter(
            db_reporters.MatrixReporter(self._local()),
            file_reporters.MatrixReporter(upload_dir, wells, mappers),
        )

    def local_isobar(self) -> db_reporters.LocalIsobarReporter:
        return db_reporters.LocalIsobarReporter(self._local())

    def ofm_isobar(self) -> db_reporters.OfmIsobarReporter:
        return db_reporters.OfmIsobarReporter(self._ofm())

    def file_isobar(
        self, template: Path, mappers: ReplaceMappers
    ) -> file_reporters.IsobarReporter:
        return file_reporters.IsobarReporter(template, mappers)

    def isobar(
        self, template: Path, mappers: ReplaceMappers
    ) -> complex_reporters.IsobarReporter:
        return complex_reporters.IsobarReporter(
            stock=self.ofm_isobar(),
            tests=self.local_isobar(),
            previous=self.file_isobar(template, mappers),
        )

    def fnv(self) -> db_reporters.FnvReporter:
        return db_reporters.FnvReporter(self._ofm())

    def matbal(self) -> complex_reporters.MatbalReporter:
        pool = self._ofm()
        return complex_reporters.MatbalReporter(
            field=db_reporters.FieldMatbalReporter(pool),
            field_alt=db_reporters.AltFieldMatbalReporter(pool),
            wells=db_reporters.WellMatbalReporter(pool),
            wells_alt=db_reporters.AltWellMatbalReporter(pool),
        )

    def mmb(self, file: Path) -> complex_reporters.MmbReporter:
        pool = self._ofm()
        return complex_reporters.MmbReporter(
            db_reporters.MmbReporter(pool),
            db_reporters.MmbAltReporter(pool),
            file_reporters.MmbReporter(file),
        )

    def compensation(self) -> db_reporters.CompensationReporter:
        return db_reporters.CompensationReporter(self._ofm())

    def local_well_test(self) -> db_reporters.LocalWellTestReporter:
        return db_reporters.LocalWellTestReporter(self._local())

    def ofm_well_test(self) -> db_reporters.OfmWellTestReporter:
        return db_reporters.OfmWellTestReporter(self._ofm())

    def well_test_history(
        self, mappers: ReplaceMappers
    ) -> complex_reporters.WellTestHistoryReporter:
        ofm = self.ofm_well_test()
        history = self.local_well_test()
        return complex_reporters.WellTestHistoryReporter(
            history=history,
            ofm=ofm,
            mappers=mappers,
        )

    def well_test(
        self, file: Path, delimiter: str, mappers: ReplaceMappers
    ) -> complex_reporters.WellTestReporter:
        ofm = self.ofm_well_test()
        history = self.local_well_test()
        return complex_reporters.WellTestReporter(
            history=history,
            results=file_reporters.WellTestReporter(file, delimiter, mappers),
            ofm=ofm,
            mappers=mappers,
        )

    def owc_resp(self) -> db_reporters.OwcRespReporter:
        return db_reporters.OwcRespReporter(self._ofm())
