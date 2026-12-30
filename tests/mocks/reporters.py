from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session, sessionmaker

from app.core.models.dto import WellTestResult
from app.infrastructure.db.dao.complex.reporters.well_test import (
    WellTestHistoryReporter,
)
from app.infrastructure.db.dao.sql.reporters import (
    FnvReporter,
    LocalWellTestReporter,
    OfmIsobarReporter,
    OfmWellTestReporter,
    OppPerYearReporter,
    OwcRespReporter,
)
from app.infrastructure.db.dao.sql.reporters.fnv import (
    EVENT_COLUMNS,
    MONTHLY_INJ_COLUMNS,
    PORO_COLUMNS,
)
from app.infrastructure.files.dao.reporters import (
    WellTestReporter as FileWellTestReporter,
)


class OppPerYearMock(OppPerYearReporter):
    def __init__(self, pool: sessionmaker[Session] | None = None) -> None:
        pass

    async def read_profiles(
        self, *, date_from: date, date_to: date
    ) -> pd.DataFrame:
        del date_from, date_to
        return pd.DataFrame(
            {
                "field": ["F1", "F2"],
                "well_name": ["W1", "W2"],
                "well_type": ["Prod", "Inj"],
                "rec_date": [datetime(2000, 1, 1), datetime(2001, 1, 1)],
                "reservoir": ["R1 R2", "R1"],
            }
        )


class FnvMock(FnvReporter):
    fake_cumwat = {
        1: {"field": [1, 1], "uwi": ["F1W1", "F1W2"], "cumwat": [100, 100]}
    }
    fake_layers = {
        1: {
            "cid": ["R1", "R1", "R2", "R2", "R2"],
            "layer_name": ["L1", "L2", "L3", "L4", "L5"],
        }
    }
    fake_poro = {
        "F1W1": {
            "layer_name": ["L1", "L2", "L3", "L4", "L5"],
            "cid": ["R1", "R1", "R2", "R2", "R2"],
            "xcoord": [100, 100, 110, 110, 110],
            "ycoord": [100, 100, 110, 110, 110],
            "ktop": [1, 1.03, 1.09, 1.15, 1.22],
            "kbot": [1.01, 1.05, 1.12, 1.2, 1.24],
            "poro": [0.1, 0.12, 0.14, 0.16, 0.18],
            "knas": [0.5, 0.5, 0.5, 0.5, 0.5],
            "h": [1, 1, 1, 1, 1],
        },
        "F1W2": {
            "layer_name": ["L1", "L3", "L4"],
            "cid": ["R1", "R2", "R2"],
            "xcoord": [500, 550, 550],
            "ycoord": [500, 550, 550],
            "ktop": [1, 1.03, 1.1],
            "kbot": [1.01, 1.05, 1.15],
            "poro": [0.2, 0.15, 0.1],
            "knas": [0.1, 0.1, 0.1],
            "h": [25, 50, 100],
        },
    }
    fake_events = {
        "F1W1": {
            "date_op": [
                datetime(2000, 1, 1),
                datetime(2000, 1, 1),
                datetime(2000, 1, 1),
                datetime(2001, 1, 1),
                datetime(2001, 1, 1),
                datetime(2002, 1, 1),
                datetime(2003, 1, 1),
                datetime(2003, 1, 1),
                datetime(2004, 1, 1),
                datetime(2000, 1, 1),
                datetime(2000, 1, 1),
            ],
            "type_action": [
                "PERFORATION",
                "PERFORATION",
                "PERFORATION",
                "GDI",
                "GDI",
                "SQUEEZE",
                "GDI",
                "GDI",
                "PERFORATION",
                "GDI",
                "GDI",
            ],
            "top": [1, 1.09, 1.22, 1.02, 1.15, 1.1, 1, 1.2, 1.14, 1.09, 1.22],
            "base": [
                1.05,
                1.2,
                1.24,
                1.1,
                1.2,
                1.2,
                1.05,
                1.24,
                1.15,
                1.2,
                1.24,
            ],
            "prof": [0, 0, 0, 70, 30, 0, 50, 50, 0, 10, 90],
        },
        "F1W2": {
            "date_op": [
                datetime(2000, 1, 1),
                datetime(2001, 1, 1),
                datetime(2002, 1, 1),
                datetime(2003, 1, 1),
                datetime(2004, 1, 1),
                datetime(2005, 1, 1),
            ],
            "type_action": [
                "PERFORATION",
                "PERFORATION",
                "PERFORATION",
                "SQUEEZE",
                "SQUEEZE",
                "SQUEEZE",
            ],
            "top": [1, 1.04, 1.12, 1, 1.04, 1.12],
            "base": [1.04, 1.12, 1.15, 1.04, 1.12, 1.15],
            "prof": [0, 0, 0, 0, 0, 0],
        },
    }
    fake_monthly_inj = {
        "F1W1": {
            "dat_rep": [
                datetime(2000, 6, 1),
                datetime(2001, 6, 1),
                datetime(2002, 6, 1),
                datetime(2003, 6, 1),
                datetime(2004, 6, 1),
            ],
            "water": [100.0, 200.0, 100.0, 50.0, 0.0],
        },
        "F1W2": {
            "dat_rep": [
                datetime(2000, 6, 1),
                datetime(2001, 6, 1),
                datetime(2002, 6, 1),
                datetime(2003, 6, 1),
                datetime(2004, 6, 1),
                datetime(2005, 6, 1),
            ],
            "water": [10.0, 10.0, 10.0, 10.0, 10.0, 0.0],
        },
    }

    def __init__(self, pool: sessionmaker[Session] | None = None) -> None:
        pass

    async def cumwat(self, field_id: int) -> pd.DataFrame:
        return pd.DataFrame(self.fake_cumwat[field_id])

    async def layers(self, field_id: int) -> pd.DataFrame:
        return pd.DataFrame(self.fake_layers[field_id])

    async def poro(
        self, alternative: bool, uwis: Sequence[str]
    ) -> pd.DataFrame:
        frames = [
            pd.DataFrame(self.fake_poro[uwi]).assign(uwi=uwi)
            for uwi in uwis
            if uwi in self.fake_poro
        ]
        if not frames:
            return pd.DataFrame(columns=list(PORO_COLUMNS))
        return pd.concat(frames, ignore_index=True)

    async def events(
        self, alternative: bool, uwis: Sequence[str]
    ) -> pd.DataFrame:
        frames = [
            pd.DataFrame(self.fake_events[uwi])
            .sort_values(["date_op", "type_action"], ascending=[True, False])
            .assign(uwi=uwi)
            for uwi in uwis
            if uwi in self.fake_events
        ]
        if not frames:
            return pd.DataFrame(columns=list(EVENT_COLUMNS))
        return pd.concat(frames, ignore_index=True)

    async def monthly_inj(self, uwis: Sequence[str]) -> pd.DataFrame:
        frames = [
            pd.DataFrame(self.fake_monthly_inj[uwi]).assign(uwi=uwi)
            for uwi in uwis
            if uwi in self.fake_monthly_inj
        ]
        if not frames:
            return pd.DataFrame(columns=list(MONTHLY_INJ_COLUMNS))
        return pd.concat(frames, ignore_index=True)


class CustomFnvMock(FnvReporter):
    """Управляемый in-memory мок ``FnvReporter`` со счётчиком вызовов."""

    def __init__(
        self,
        *,
        cumwat: pd.DataFrame,
        layers: pd.DataFrame,
        poro: pd.DataFrame | None = None,
        events: pd.DataFrame | None = None,
        monthly_inj: pd.DataFrame | None = None,
        fail_on: str | None = None,
    ) -> None:
        self._cumwat_df = cumwat
        self._layers_df = layers
        self._poro_df = (
            poro
            if poro is not None
            else pd.DataFrame(columns=list(PORO_COLUMNS))
        )
        self._events_df = (
            events
            if events is not None
            else pd.DataFrame(columns=list(EVENT_COLUMNS))
        )
        self._monthly_inj_df = (
            monthly_inj
            if monthly_inj is not None
            else pd.DataFrame(columns=list(MONTHLY_INJ_COLUMNS))
        )
        self._fail_on = fail_on
        self.calls: list[str] = []
        self.alternative_calls: list[tuple[str, bool]] = []

    async def cumwat(self, field_id: int) -> pd.DataFrame:
        self.calls.append("cumwat")
        if self._fail_on == "cumwat":
            raise RuntimeError("boom in cumwat")
        return self._cumwat_df.copy()

    async def layers(self, field_id: int) -> pd.DataFrame:
        self.calls.append("layers")
        return self._layers_df.copy()

    async def poro(
        self, alternative: bool, uwis: Sequence[str]
    ) -> pd.DataFrame:
        self.calls.append("poro")
        self.alternative_calls.append(("poro", alternative))
        if not uwis or self._poro_df.empty:
            return pd.DataFrame(columns=list(PORO_COLUMNS))
        return self._poro_df[self._poro_df["uwi"].isin(uwis)].copy()

    async def events(
        self, alternative: bool, uwis: Sequence[str]
    ) -> pd.DataFrame:
        self.calls.append("events")
        self.alternative_calls.append(("events", alternative))
        if not uwis or self._events_df.empty:
            return pd.DataFrame(columns=list(EVENT_COLUMNS))
        return self._events_df[self._events_df["uwi"].isin(uwis)].copy()

    async def monthly_inj(self, uwis: Sequence[str]) -> pd.DataFrame:
        self.calls.append("monthly_inj")
        if not uwis or self._monthly_inj_df.empty:
            return pd.DataFrame(columns=list(MONTHLY_INJ_COLUMNS))
        return self._monthly_inj_df[
            self._monthly_inj_df["uwi"].isin(uwis)
        ].copy()


class OwcRespMock(OwcRespReporter):
    def __init__(
        self,
        pool: sessionmaker[Session] | None = None,
        empty_depths: bool = False,
        empty_rates: bool = False,
        empty_water_compressibility: bool = False,
        empty_optional: bool = False,
        missing_bottom_perf: bool = False,
        empty_frac: bool = False,
    ) -> None:
        self.empty_depths = empty_depths
        self.empty_rates = empty_rates
        self.empty_water_compressibility = empty_water_compressibility
        self.empty_optional = empty_optional
        self.missing_bottom_perf = missing_bottom_perf
        self.empty_frac = empty_frac
        # сколько раз отчёт читал свойства — для проверки единственной
        # загрузки при параллельной сборке файлов
        self.read_all_calls = 0

    def _optional(self, value: Any) -> Any:
        """Необязательное свойство: пусто, если OFM его не отдал."""
        return None if self.empty_optional else value

    async def read_all(
        self,
        *,
        field_id: int,
        reservoir_id: int,
        well: str,
        on_date: date,
    ) -> dict[str, pd.DataFrame]:
        self.read_all_calls += 1
        # NULL из ТР/МЭР приходит как NaN числовой колонки read_sql_query
        rates_missing = self.empty_rates or self.empty_optional
        rate = float("nan") if rates_missing else None
        # отсутствие ГФХ в Oracle приходит как None (object-колонка)
        water_compressibility = (
            None
            if self.empty_water_compressibility or self.empty_optional
            else 0.00004
        )
        props = pd.DataFrame(
            {
                # идентификация скважины и объекта есть всегда
                "field": [f"F{field_id}"],
                "well": [well],
                "branch": [f"{well}B1"],
                "reservoir": [f"R{reservoir_id}"],
                "on_date": [pd.to_datetime(on_date)],
                # ниже — свойства, которых в OFM может не быть
                "elevation": [self._optional(10.0)],
                "abs_depth_owc": [self._optional(100.0)],
                "field_code": [self._optional("FC1")],
                "surface_oil_density": [self._optional(0.85)],
                "reservoir_oil_density": [self._optional(0.8)],
                "water_density": [self._optional(1.1)],
                "init_resp": [self._optional(250.0)],
                "bubble_resp": [self._optional(150.0)],
                "gas_factor": [self._optional(60.0)],
                "oil_viscosity": [self._optional(2.5)],
                "water_viscosity": [self._optional(0.7)],
                "oil_fvf": [self._optional(1.2)],
                "reservoir_temperature": [self._optional(40.0)],
                "oil_compressibility": [self._optional(0.00012)],
                "water_compressibility": [water_compressibility],
                "top_perf": [self._optional(100.0)],
                "bottom_perf": [
                    None if self.missing_bottom_perf else self._optional(130.0)
                ],
                "well_radius": [self._optional(0.08)],
                # ГРП: None, если событий нет или OFM его не отдал
                "latest_frac_date": [
                    None
                    if self.empty_frac or self.empty_optional
                    else pd.Timestamp(2024, 6, 15)
                ],
                "oil_rate": [rate if rates_missing else 12.0],
                "liq_rate": [rate if rates_missing else 30.0],
                "watercut": [rate if rates_missing else 20.0],
                "tr_bhp": [rate if rates_missing else 95.0],
                "region": [self._optional("Region")],
                "workshop": [self._optional("Workshop")],
                # куст — исключение: при отсутствии остаётся пустым
                "pad": [None if self.empty_optional else "Pad 1"],
                "wellbore": [self._optional("Vertical")],
                "well_mode": [self._optional("Production")],
                "well_mode_sdes": [self._optional("НЕФ")],
                "well_lift": [self._optional("ESP")],
                "well_status": [self._optional("Working")],
            }
        )
        if self.empty_depths:
            depths = pd.DataFrame(columns=["md", "tvd", "offset"])
        else:
            depths = pd.DataFrame(
                {
                    "md": [0.0, 50.0, 100.0, 150.0],
                    "tvd": [0.0, 50.0, 100.0, 150.0],
                    "offset": [0.0, 0.0, 0.0, 0.0],
                }
            )
        return {"props": props, "depths": depths}


class FileWellTestMock(FileWellTestReporter):
    def __init__(self, results: list[WellTestResult]) -> None:
        self.results = results

    async def get_results(self) -> list[WellTestResult]:
        return self.results


class LocalWellTestMock(LocalWellTestReporter):
    def __init__(self, tests: pd.DataFrame) -> None:
        self.tests = tests
        self.calls: list[dict[str, Any]] = []

    async def read_gtms(
        self,
        *,
        field: str,
        well: str,
        date_from: date,
        date_to: date,
    ) -> pd.DataFrame:
        self.calls.append(
            {
                "method": "read_gtms",
                "field": field,
                "well": well,
                "date_from": date_from,
                "date_to": date_to,
            }
        )
        return pd.DataFrame()

    async def read_tests(
        self,
        *,
        field: str,
        well: str,
        reservoirs: Sequence[str],
        report_date: date,
    ) -> pd.DataFrame:
        self.calls.append(
            {
                "method": "read_tests",
                "field": field,
                "well": well,
                "reservoirs": list(reservoirs),
                "report_date": report_date,
            }
        )
        return self.tests

    async def read_neighb_tests(
        self,
        *,
        uids: Sequence[str],
        date_from: date,
        report_date: date,
    ) -> pd.DataFrame:
        self.calls.append(
            {
                "method": "read_neighb_tests",
                "uids": list(uids),
                "date_from": date_from,
                "report_date": report_date,
            }
        )
        return pd.DataFrame()


class OfmWellTestMock(OfmWellTestReporter):
    """Мок OFM-репортера ГДИС с управляемыми стволами и перфорациями."""

    def __init__(
        self,
        pool: sessionmaker[Session] | None = None,
        *,
        found: dict[tuple[str, str, date], str] | None = None,
    ) -> None:
        self.calls: list[dict[str, Any]] = []
        self.found = found or {}

    async def read_branches(
        self,
        *,
        fields: Sequence[str],
        well: str,
        cids: Sequence[str],
        end_date: date,
    ) -> pd.DataFrame:
        self.calls.append(
            {
                "method": "read_branches",
                "fields": list(fields),
                "well": well,
                "cids": list(cids),
                "end_date": end_date,
            }
        )
        branch = self.found.get((well, cids[0], end_date))
        if branch is None:
            return pd.DataFrame(columns=["branch"])
        return pd.DataFrame({"branch": [branch]})

    async def read_perfs(
        self,
        *,
        fields: Sequence[str],
        wells: Sequence[str],
        cids: Sequence[str],
        history_start: date,
    ) -> pd.DataFrame:
        self.calls.append(
            {
                "method": "read_perfs",
                "fields": list(fields),
                "wells": list(wells),
                "cids": list(cids),
                "history_start": history_start,
            }
        )
        # на дату истории работали два ствола, выбирается W1B2
        return pd.DataFrame(
            {
                "field": ["F1", "F1"],
                "well": ["W1", "W1"],
                "reservoir": ["R1", "R1"],
                "branch": ["W1B1", "W1B2"],
                "comp_date": [date(2026, 1, 1), date(2026, 1, 1)],
                "close_date": [None, None],
            }
        )

    async def read_neighbs(
        self,
        *,
        field: str,
        well: str,
        reservoirs: Sequence[str],
        radius: float,
    ) -> pd.DataFrame:
        self.calls.append(
            {
                "method": "read_neighbs",
                "field": field,
                "well": well,
                "reservoirs": list(reservoirs),
                "radius": radius,
            }
        )
        # схема как у select_ofm_neighbs: расстояние входит в выборку
        return pd.DataFrame(
            {
                "field": ["F1"],
                "well": ["W1"],
                "reservoir": ["R1"],
                "distance": [0.5],
            }
        )

    async def read_pvt(
        self,
        *,
        field: str,
        well: str,
        reservoirs: Sequence[str],
    ) -> pd.DataFrame:
        self.calls.append(
            {
                "method": "read_pvt",
                "field": field,
                "well": well,
                "reservoirs": list(reservoirs),
            }
        )
        # схема как у select_pvt_props: объект и давления насыщения
        return pd.DataFrame(
            {
                "reservoir": ["R1"],
                "p_init": [150.0],
                "p_bubble": [100.0],
            }
        )


class OfmIsobarMock(OfmIsobarReporter):
    def __init__(self, pool: sessionmaker[Session] | None = None) -> None:
        pass

    async def read_stock(
        self, *, stock_date: date, on_date: date
    ) -> pd.DataFrame:
        del stock_date, on_date
        # W2B1 — прежний ствол W2: квартальный замер W2 должен попасть в него.
        # W6 — ствол с открытым НЛД-интервалом, W7 — обычная открытая
        # перфорация: у обоих давлений техрежима нет.
        # W8 — текущий фонд без открытой перфорации, W9 — текущий фонд с
        # НЛД и открытой перфорацией на других объектах (R2/R3),
        # W10B1 — прежний ствол без текущего ствола на объекте.
        return pd.DataFrame(
            {
                "field": [
                    "F1",
                    "F1",
                    "F1",
                    "F1",
                    "F1",
                    "F1",
                    "F1",
                    "F1",
                    "F1",
                    "F1",
                    "F1",
                ],
                "well_name": [
                    "W1",
                    "W2",
                    "W2B1",
                    "W3",
                    "W6",
                    "W7",
                    "W8",
                    "W9",
                    "W10B1",
                    "W9",
                    "W9",
                ],
                "parent": [
                    "W1",
                    "W2",
                    "W2",
                    "W3",
                    "W6",
                    "W7",
                    "W8",
                    "W9",
                    "W10",
                    "W9",
                    "W9",
                ],
                "reservoir": [
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "R2",
                    "R3",
                ],
                "cid": [
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "R1",
                    "Бш",
                    "Тур",
                ],
                "type_": [
                    "неф",
                    "наг",
                    "наг",
                    "неф",
                    "неф",
                    "наг",
                    "неф",
                    "неф",
                    "наг",
                    "неф",
                    "наг",
                ],
                "status": [
                    "раб.",
                    "раб.",
                    "стар. ствол",
                    "раб.",
                    "НЛД",
                    "открыт. перф.",
                    "раб.",
                    "раб.",
                    "стар. ствол",
                    "НЛД",
                    "открыт. перф.",
                ],
                "has_open_perf": [1, 1, 0, 1, 0, 1, 0, 0, 0, 0, 1],
                "p_init": [
                    110.0,
                    120.0,
                    120.0,
                    130.0,
                    140.0,
                    150.0,
                    160.0,
                    170.0,
                    180.0,
                    190.0,
                    200.0,
                ],
                "p_bubble": [
                    60.0,
                    70.0,
                    70.0,
                    80.0,
                    90.0,
                    100.0,
                    110.0,
                    120.0,
                    130.0,
                    140.0,
                    150.0,
                ],
                "p_tr": [
                    101.0,
                    111.0,
                    None,
                    121.0,
                    None,
                    None,
                    131.0,
                    141.0,
                    None,
                    None,
                    None,
                ],
                "p_bhp": [
                    95.0,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                ],
            }
        )

    async def read_perfs(
        self,
        rows: Sequence[tuple[str, str, str]],
        previous_date: date,
    ) -> pd.DataFrame:
        # на дату квартального замера W2 работал ствол W2B1
        return pd.DataFrame(
            {
                "field": ["F1"],
                "well": ["W2"],
                "reservoir": ["R1"],
                "branch": ["W2B1"],
                "comp_date": [date(2026, 1, 1)],
                "close_date": [None],
            }
        )


class BrokenWellTestHistoryMock(WellTestHistoryReporter):
    """История ГДИС, чтение которой всегда падает."""

    async def read_all(self, **params: Any) -> dict[str, pd.DataFrame]:
        raise RuntimeError("история ГДИС недоступна")


class WellTestGenerateDaoMock:
    """ДАО с готовыми данными ГДИС: ``read_all`` без обращений к БД."""

    def __init__(self, dfs: dict[str, pd.DataFrame]) -> None:
        self.dfs = dfs
        self.read_all_args: dict[str, Any] | None = None

    async def read_all(
        self,
        *,
        results: list[WellTestResult],
        gtm_period: int,
        gdis_period: int,
        radius: float,
    ) -> dict[str, pd.DataFrame]:
        self.read_all_args = {
            "results": results,
            "gtm_period": gtm_period,
            "gdis_period": gdis_period,
            "radius": radius,
        }
        return self.dfs
