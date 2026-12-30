import ast
import logging
import math
import zipfile
from collections.abc import Generator
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import structlog

from app.common.config.models.paths import Paths
from app.core.models.dto import TaskFNV, UneftFieldDB
from app.core.models.enums import ReportName
from app.core.services.reports.fnv import (
    FnvDeps,
    FnvFieldData,
    calculate_fnv,
    fnv_report,
)
from app.core.utils.process_pool import ProcessPoolManager
from app.infrastructure.redis.dao.arq import _error_message
from tests.mocks.reporters import CustomFnvMock, FnvMock


def _bind_log_context() -> None:
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(
        request_id="req-fnv-test", user_id="test_user"
    )


def _make_task(
    *,
    field_id: int = 1,
    field_name: str = "F1",
    min_radius: float = 0.0,
    alternative: bool = False,
) -> TaskFNV:
    return TaskFNV(
        name=ReportName.fnv,
        field=UneftFieldDB(id=field_id, name=field_name),
        min_radius=min_radius,
        alternative=alternative,
    )


def _read_contour_radii(path: Path, cx: float, cy: float) -> list[float]:
    lines = path.read_text(encoding="utf-8").splitlines()
    blocks: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = []
    for line in lines:
        if line == "/":
            if current:
                blocks.append(current)
                current = []
        else:
            x_str, y_str = line.split()
            current.append((float(x_str), float(y_str)))
    radii: list[float] = []
    for block in blocks:
        assert len(block) == 51
        x0, y0 = block[0]
        radii.append(math.hypot(x0 - cx, y0 - cy))
    return radii


def _two_layer_poro(uwi: str = "W1") -> pd.DataFrame:
    return pd.DataFrame(
        {
            "uwi": [uwi, uwi],
            "layer_name": ["L1", "L2"],
            "cid": ["R1", "R1"],
            "xcoord": [100.0, 100.0],
            "ycoord": [200.0, 200.0],
            "ktop": [1.00, 1.04],
            "kbot": [1.02, 1.06],
            "poro": [0.2, 0.2],
            "knas": [0.5, 0.5],
            "h": [1.0, 1.0],
        }
    )


@pytest.fixture(scope="module")
def fnv_pool() -> Generator[ProcessPoolManager, None, None]:
    pool = ProcessPoolManager(max_workers=1)
    try:
        yield pool
    finally:
        pool.close()


@pytest.mark.asyncio
async def test_fnv_report_matches_golden_files(
    tmp_path: Path,
    result_dir: Path,
    caplog: pytest.LogCaptureFixture,
    fnv_pool: ProcessPoolManager,
) -> None:
    caplog.set_level(logging.DEBUG)
    _bind_log_context()
    out_dir = tmp_path / "run"
    deps = FnvDeps(dao=FnvMock(), pool=fnv_pool)
    await fnv_report(_make_task(), out_dir, deps)

    golden_files = sorted((result_dir / "fnv" / "F1").glob("*.txt"))
    assert len(golden_files) == 5
    for golden in golden_files:
        actual = out_dir / "F1" / golden.name
        assert actual.is_file(), f"missing {golden.name}"
        raw = actual.read_bytes()
        assert b"\r\n" in raw
        assert raw == golden.read_bytes()

    log_file = out_dir / "F1" / "fnv.log"
    assert log_file.is_file()
    log_text = log_file.read_text(encoding="utf-8")
    assert "*ignore* GDI" in log_text
    assert "Finish" in log_text

    archive = tmp_path / "run.zip"
    assert archive.is_file()
    with zipfile.ZipFile(archive) as zf:
        names = set(zf.namelist())
        assert "F1/fnv.log" in names
        for golden in golden_files:
            assert f"F1/{golden.name}" in names


@pytest.mark.asyncio
async def test_fnv_report_executes_five_batch_queries_not_n_plus_one(
    tmp_path: Path,
    fnv_pool: ProcessPoolManager,
) -> None:
    _bind_log_context()
    poro = pd.concat(
        [_two_layer_poro("W1"), _two_layer_poro("W2"), _two_layer_poro("W3")],
        ignore_index=True,
    )
    events = pd.DataFrame(
        {
            "uwi": ["W1", "W1", "W2", "W2", "W3", "W3"],
            "date_op": [
                datetime(2000, 1, 1),
                datetime(2001, 1, 1),
                datetime(2000, 1, 1),
                datetime(2001, 1, 1),
                datetime(2000, 1, 1),
                datetime(2001, 1, 1),
            ],
            "type_action": [
                "PERFORATION",
                "SQUEEZE",
                "PERFORATION",
                "SQUEEZE",
                "PERFORATION",
                "SQUEEZE",
            ],
            "top": [1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
            "base": [1.02, 1.02, 1.02, 1.02, 1.02, 1.02],
            "prof": [0, 0, 0, 0, 0, 0],
        }
    )
    inj = pd.DataFrame(
        {
            "uwi": ["W1", "W2", "W3"],
            "dat_rep": [
                datetime(2000, 6, 1),
                datetime(2000, 6, 1),
                datetime(2000, 6, 1),
            ],
            "water": [100.0, 100.0, 100.0],
        }
    )
    dao = CustomFnvMock(
        cumwat=pd.DataFrame(
            {
                "field": [1, 1, 1],
                "uwi": ["W1", "W2", "W3"],
                "cumwat": [100.0, 100.0, 100.0],
            }
        ),
        layers=pd.DataFrame({"cid": ["R1"], "layer_name": ["L1"]}),
        poro=poro,
        events=events,
        monthly_inj=inj,
    )
    out = tmp_path / "batch"
    await fnv_report(_make_task(), out, FnvDeps(dao=dao, pool=fnv_pool))

    assert sorted(dao.calls) == [
        "cumwat",
        "events",
        "layers",
        "monthly_inj",
        "poro",
    ]
    radii = _read_contour_radii(out / "F1" / "R1_L1.txt", 100.0, 200.0)
    assert len(radii) == 3


@pytest.mark.asyncio
async def test_fnv_report_min_radius_filters_contours(
    tmp_path: Path, fnv_pool: ProcessPoolManager
) -> None:
    _bind_log_context()
    out_dir = tmp_path / "run"
    deps = FnvDeps(dao=FnvMock(), pool=fnv_pool)
    # L1 has F1W1 r≈8.567 and F1W2 r≈0.508; min_radius=5.0 keeps only F1W1,
    # while min_radius=100.0 drops every contour file.
    await fnv_report(_make_task(min_radius=5.0), out_dir, deps)
    radii_l1 = _read_contour_radii(out_dir / "F1" / "R1_L1.txt", 100.0, 100.0)
    assert len(radii_l1) == 1
    assert radii_l1[0] == pytest.approx(8.567, abs=1e-3)

    out_dir_high = tmp_path / "run_high"
    await fnv_report(_make_task(min_radius=100.0), out_dir_high, deps)
    assert list((out_dir_high / "F1").glob("*.txt")) == []


def test_calculate_fnv_same_date_collision_respects_first_event() -> None:
    data = FnvFieldData(
        field_name="F1",
        well_names=pd.DataFrame(
            {"field": [1], "uwi": ["W1"], "cumwat": [100.0]}
        ),
        layers=pd.DataFrame({"cid": ["R1", "R1"], "layer_name": ["L1", "L2"]}),
        poro=_two_layer_poro("W1"),
        events=pd.DataFrame(
            {
                "uwi": ["W1", "W1", "W1"],
                "date_op": [
                    datetime(2000, 1, 1),
                    datetime(2000, 1, 1),
                    datetime(2001, 1, 1),
                ],
                "type_action": ["GDI", "PERFORATION", "SQUEEZE"],
                "top": [1.04, 1.00, 1.00],
                "base": [1.06, 1.02, 1.06],
                "prof": [100, 0, 0],
            }
        ),
        monthly_inj=pd.DataFrame(
            {
                "uwi": ["W1"],
                "dat_rep": [datetime(2000, 6, 1)],
                "water": [100.0],
            }
        ),
    )

    result = calculate_fnv(data, min_radius=0.0, as_of_date=date(2025, 1, 1))
    assert ("R1", "L1") not in result.layer_contours
    assert ("R1", "L2") in result.layer_contours
    assert any("*ignore* PERFORATION" in e.message for e in result.logs)


def test_calculate_fnv_gdi_does_not_overwrite_last_perf() -> None:
    poro = pd.DataFrame(
        {
            "uwi": ["W1", "W1", "W1"],
            "layer_name": ["L1", "L2", "L3"],
            "cid": ["R1", "R1", "R1"],
            "xcoord": [100.0, 100.0, 100.0],
            "ycoord": [200.0, 200.0, 200.0],
            "ktop": [1.00, 1.04, 1.08],
            "kbot": [1.02, 1.06, 1.10],
            "poro": [0.2, 0.2, 0.2],
            "knas": [0.5, 0.5, 0.5],
            "h": [1.0, 1.0, 1.0],
        }
    )
    events = pd.DataFrame(
        {
            "uwi": ["W1", "W1", "W1", "W1"],
            "date_op": [
                datetime(2000, 1, 1),
                datetime(2001, 1, 1),
                datetime(2002, 1, 1),
                datetime(2003, 1, 1),
            ],
            "type_action": ["PERFORATION", "GDI", "PERFORATION", "SQUEEZE"],
            "top": [1.00, 1.04, 1.08, 1.00],
            "base": [1.02, 1.06, 1.10, 1.10],
            "prof": [0, 100, 0, 0],
        }
    )
    data = FnvFieldData(
        field_name="F1",
        well_names=pd.DataFrame(
            {"field": [1], "uwi": ["W1"], "cumwat": [100.0]}
        ),
        layers=pd.DataFrame(
            {"cid": ["R1", "R1", "R1"], "layer_name": ["L1", "L2", "L3"]}
        ),
        poro=poro,
        events=events,
        # Injection ONLY in [2002-01-01, 2003-01-01): should split 50/50
        # between L1 (from last_perf) and L3 (new perf), 0 for L2 (old GDI).
        monthly_inj=pd.DataFrame(
            {
                "uwi": ["W1"],
                "dat_rep": [datetime(2002, 6, 1)],
                "water": [100.0],
            }
        ),
    )

    result = calculate_fnv(data, min_radius=0.0, as_of_date=date(2025, 1, 1))
    expected_r = math.sqrt(50.0 / (math.pi * 0.2 * 1.0))
    assert ("R1", "L2") not in result.layer_contours
    c1 = result.layer_contours[("R1", "L1")][0]
    c3 = result.layer_contours[("R1", "L3")][0]
    assert math.hypot(c1[0, 0] - 100.0, c1[0, 1] - 200.0) == pytest.approx(
        expected_r
    )
    assert math.hypot(c3[0, 0] - 100.0, c3[0, 1] - 200.0) == pytest.approx(
        expected_r
    )


def test_calculate_fnv_zero_thickness_gdi_uses_0_1_denominator() -> None:
    # Zero-thickness GDI at L1 (top=base=1.00 -> base=100.1, 1 cm cell gets
    # 0.5/0.1 = 5.0) + normal GDI on L2 (2 cm cells, 0.5/2 = 0.25 each,
    # sum = 0.5). Total = 5.5 -> L1 gets 100.0 and L2 gets 10.0 of 110.0.
    data = FnvFieldData(
        field_name="F1",
        well_names=pd.DataFrame(
            {"field": [1], "uwi": ["W1"], "cumwat": [110.0]}
        ),
        layers=pd.DataFrame({"cid": ["R1", "R1"], "layer_name": ["L1", "L2"]}),
        poro=_two_layer_poro("W1"),
        events=pd.DataFrame(
            {
                "uwi": ["W1", "W1", "W1"],
                "date_op": [
                    datetime(2000, 1, 1),
                    datetime(2000, 1, 1),
                    datetime(2001, 1, 1),
                ],
                "type_action": ["GDI", "GDI", "SQUEEZE"],
                "top": [1.00, 1.04, 1.00],
                "base": [1.00, 1.06, 1.06],
                "prof": [50, 50, 0],
            }
        ),
        monthly_inj=pd.DataFrame(
            {
                "uwi": ["W1"],
                "dat_rep": [datetime(2000, 6, 1)],
                "water": [110.0],
            }
        ),
    )

    result = calculate_fnv(data, min_radius=0.0, as_of_date=date(2025, 1, 1))
    c1 = result.layer_contours[("R1", "L1")][0]
    c2 = result.layer_contours[("R1", "L2")][0]
    assert math.hypot(c1[0, 0] - 100.0, c1[0, 1] - 200.0) == pytest.approx(
        math.sqrt(100.0 / (math.pi * 0.2 * 1.0))
    )
    assert math.hypot(c2[0, 0] - 100.0, c2[0, 1] - 200.0) == pytest.approx(
        math.sqrt(10.0 / (math.pi * 0.2 * 1.0))
    )
    assert any("(100 - 100.1)" in e.message for e in result.logs)


def test_calculate_fnv_gap_between_layers_absorbs_share() -> None:
    data = FnvFieldData(
        field_name="F1",
        well_names=pd.DataFrame(
            {"field": [1], "uwi": ["W1"], "cumwat": [60.0]}
        ),
        layers=pd.DataFrame({"cid": ["R1", "R1"], "layer_name": ["L1", "L2"]}),
        # L1: 100..102, gap: 102..104, L2: 104..106
        poro=_two_layer_poro("W1"),
        events=pd.DataFrame(
            {
                "uwi": ["W1", "W1"],
                "date_op": [datetime(2000, 1, 1), datetime(2001, 1, 1)],
                "type_action": ["PERFORATION", "SQUEEZE"],
                "top": [1.00, 1.00],
                "base": [1.06, 1.06],
                "prof": [0, 0],
            }
        ),
        monthly_inj=pd.DataFrame(
            {
                "uwi": ["W1"],
                "dat_rep": [datetime(2000, 6, 1)],
                "water": [60.0],
            }
        ),
    )

    result = calculate_fnv(data, min_radius=0.0, as_of_date=date(2025, 1, 1))
    expected_r = math.sqrt(20.0 / (math.pi * 0.2 * 1.0))
    for key in (("R1", "L1"), ("R1", "L2")):
        contour = result.layer_contours[key][0]
        assert math.hypot(
            contour[0, 0] - 100.0, contour[0, 1] - 200.0
        ) == pytest.approx(expected_r)


def test_calculate_fnv_skips_well_without_porosity() -> None:
    data = FnvFieldData(
        field_name="F1",
        well_names=pd.DataFrame(
            {"field": [1, 1], "uwi": ["W_EMPTY", "W_OK"], "cumwat": [50, 100]}
        ),
        layers=pd.DataFrame({"cid": ["R1", "R1"], "layer_name": ["L1", "L2"]}),
        poro=_two_layer_poro("W_OK"),
        events=pd.DataFrame(
            {
                "uwi": ["W_OK", "W_OK"],
                "date_op": [datetime(2000, 1, 1), datetime(2001, 1, 1)],
                "type_action": ["PERFORATION", "SQUEEZE"],
                "top": [1.00, 1.00],
                "base": [1.02, 1.02],
                "prof": [0, 0],
            }
        ),
        monthly_inj=pd.DataFrame(
            {
                "uwi": ["W_OK"],
                "dat_rep": [datetime(2000, 6, 1)],
                "water": [100.0],
            }
        ),
    )

    result = calculate_fnv(data, min_radius=0.0, as_of_date=date(2025, 1, 1))
    assert result.wells_with_profiles == 1
    assert ("R1", "L1") in result.layer_contours
    assert any(
        e.level == logging.ERROR and "нет пористости" in e.message
        for e in result.logs
    )
    assert any(
        e.level == logging.WARNING
        and "F1: скважин с профилями: 1" in e.message
        for e in result.logs
    )


def test_calculate_fnv_respects_as_of_date_and_does_not_mutate_inputs() -> (
    None
):
    poro = _two_layer_poro("W1")
    events = pd.DataFrame(
        {
            "uwi": ["W1"],
            "date_op": [datetime(2000, 1, 1)],
            "type_action": ["PERFORATION"],
            "top": [1.00],
            "base": [1.02],
            "prof": [0.0],
        }
    )
    monthly_inj = pd.DataFrame(
        {
            "uwi": ["W1", "W1"],
            "dat_rep": [datetime(2000, 6, 1), datetime(2026, 6, 1)],
            "water": [40.0, 60.0],
        }
    )
    poro_before = poro.copy()
    events_before = events.copy()
    inj_before = monthly_inj.copy()

    data = FnvFieldData(
        field_name="F1",
        well_names=pd.DataFrame(
            {"field": [1], "uwi": ["W1"], "cumwat": [100.0]}
        ),
        layers=pd.DataFrame({"cid": ["R1"], "layer_name": ["L1"]}),
        poro=poro,
        events=events,
        monthly_inj=monthly_inj,
    )

    # With as_of_date=2025-01-01, only 40.0 in 2000 is included (60.0 in 2026
    # falls after as_of_date).
    result_2025 = calculate_fnv(
        data, min_radius=0.0, as_of_date=date(2025, 1, 1)
    )
    c_2025 = result_2025.layer_contours[("R1", "L1")][0]
    assert math.hypot(
        c_2025[0, 0] - 100.0, c_2025[0, 1] - 200.0
    ) == pytest.approx(math.sqrt(40.0 / (math.pi * 0.2 * 1.0)))

    # With as_of_date=2027-01-01, both 40.0 + 60.0 = 100.0 are included.
    result_2027 = calculate_fnv(
        data, min_radius=0.0, as_of_date=date(2027, 1, 1)
    )
    c_2027 = result_2027.layer_contours[("R1", "L1")][0]
    assert math.hypot(
        c_2027[0, 0] - 100.0, c_2027[0, 1] - 200.0
    ) == pytest.approx(math.sqrt(100.0 / (math.pi * 0.2 * 1.0)))

    pd.testing.assert_frame_equal(poro, poro_before)
    pd.testing.assert_frame_equal(events, events_before)
    pd.testing.assert_frame_equal(monthly_inj, inj_before)


def test_calculate_fnv_ignores_events_after_as_of_date() -> None:
    data = FnvFieldData(
        field_name="F1",
        well_names=pd.DataFrame(
            {"field": [1], "uwi": ["W1"], "cumwat": [100.0]}
        ),
        layers=pd.DataFrame({"cid": ["R1"], "layer_name": ["L1"]}),
        poro=_two_layer_poro("W1"),
        events=pd.DataFrame(
            {
                "uwi": ["W1", "W1", "W1"],
                "date_op": [
                    datetime(2000, 1, 1),
                    datetime(2025, 1, 1),
                    datetime(2026, 7, 1),
                ],
                "type_action": ["PERFORATION", "PERFORATION", "SQUEEZE"],
                "top": [1.00, 1.00, 1.00],
                "base": [1.02, 1.02, 1.02],
                "prof": [0.0, 0.0, 0.0],
            }
        ),
        monthly_inj=pd.DataFrame(
            {
                "uwi": ["W1", "W1"],
                "dat_rep": [datetime(2000, 6, 1), datetime(2026, 6, 1)],
                "water": [40.0, 60.0],
            }
        ),
    )

    result = calculate_fnv(data, min_radius=0.0, as_of_date=date(2025, 1, 1))
    contour = result.layer_contours[("R1", "L1")][0]
    assert math.hypot(
        contour[0, 0] - 100.0, contour[0, 1] - 200.0
    ) == pytest.approx(math.sqrt(40.0 / (math.pi * 0.2 * 1.0)))


def test_calculate_fnv_interval_boundaries_are_half_open() -> None:
    data = FnvFieldData(
        field_name="F1",
        well_names=pd.DataFrame(
            {"field": [1], "uwi": ["W1"], "cumwat": [100.0]}
        ),
        layers=pd.DataFrame({"cid": ["R1", "R1"], "layer_name": ["L1", "L2"]}),
        poro=_two_layer_poro("W1"),
        events=pd.DataFrame(
            {
                "uwi": ["W1", "W1"],
                "date_op": [datetime(2000, 1, 1), datetime(2001, 1, 1)],
                "type_action": ["GDI", "GDI"],
                "top": [1.00, 1.04],
                "base": [1.02, 1.06],
                "prof": [100.0, 100.0],
            }
        ),
        # 2000-01-01 == date_from -> [2000-01-01, 2001-01-01) -> L1 gets 25
        # 2001-01-01 == date_to/next date_from -> L2 gets 50 (not L1)
        # 2002-01-01 == as_of_date -> excluded
        monthly_inj=pd.DataFrame(
            {
                "uwi": ["W1", "W1", "W1"],
                "dat_rep": [
                    datetime(2000, 1, 1),
                    datetime(2001, 1, 1),
                    datetime(2002, 1, 1),
                ],
                "water": [25.0, 50.0, 100.0],
            }
        ),
    )

    result = calculate_fnv(data, min_radius=0.0, as_of_date=date(2002, 1, 1))
    c1 = result.layer_contours[("R1", "L1")][0]
    c2 = result.layer_contours[("R1", "L2")][0]
    assert math.hypot(c1[0, 0] - 100.0, c1[0, 1] - 200.0) == pytest.approx(
        math.sqrt(25.0 / (math.pi * 0.2 * 1.0))
    )
    assert math.hypot(c2[0, 0] - 100.0, c2[0, 1] - 200.0) == pytest.approx(
        math.sqrt(50.0 / (math.pi * 0.2 * 1.0))
    )


def test_calculate_fnv_ignores_null_cid_and_zero_porosity() -> None:
    poro = _two_layer_poro("W1")
    poro.loc[poro["layer_name"] == "L2", "poro"] = 0.0
    data = FnvFieldData(
        field_name="F1",
        well_names=pd.DataFrame(
            {"field": [1], "uwi": ["W1"], "cumwat": [100.0]}
        ),
        layers=pd.DataFrame(
            {
                "cid": ["R1", None, np.nan, "R1"],
                "layer_name": ["L1", "L1", "L1", "L2"],
            }
        ),
        poro=poro,
        events=pd.DataFrame(
            {
                "uwi": ["W1"],
                "date_op": [datetime(2000, 1, 1)],
                "type_action": ["PERFORATION"],
                "top": [1.00],
                "base": [1.06],
                "prof": [0.0],
            }
        ),
        monthly_inj=pd.DataFrame(
            {
                "uwi": ["W1", "W1"],
                "dat_rep": [datetime(2000, 6, 1), pd.NaT],
                "water": [60.0, 999.0],
            }
        ),
    )

    result = calculate_fnv(data, min_radius=0.0, as_of_date=date(2025, 1, 1))
    assert list(result.layer_contours.keys()) == [("R1", "L1")]
    contour = result.layer_contours[("R1", "L1")][0]
    assert np.isfinite(contour).all()


@pytest.mark.asyncio
async def test_fnv_report_forwards_alternative_flag(
    tmp_path: Path, fnv_pool: ProcessPoolManager
) -> None:
    _bind_log_context()
    dao = CustomFnvMock(
        cumwat=pd.DataFrame({"field": [1], "uwi": ["W1"], "cumwat": [100.0]}),
        layers=pd.DataFrame({"cid": ["R1"], "layer_name": ["L1"]}),
        poro=_two_layer_poro("W1"),
    )
    out = tmp_path / "alt"
    await fnv_report(
        _make_task(alternative=True), out, FnvDeps(dao=dao, pool=fnv_pool)
    )
    assert sorted(dao.alternative_calls) == [("events", True), ("poro", True)]


@pytest.mark.asyncio
async def test_fnv_report_empty_events_and_empty_cumwat(
    tmp_path: Path, fnv_pool: ProcessPoolManager
) -> None:
    _bind_log_context()
    dao_no_events = CustomFnvMock(
        cumwat=pd.DataFrame({"field": [1], "uwi": ["W1"], "cumwat": [100.0]}),
        layers=pd.DataFrame({"cid": ["R1"], "layer_name": ["L1"]}),
        poro=_two_layer_poro("W1"),
    )
    out1 = tmp_path / "no_events"
    await fnv_report(
        _make_task(), out1, FnvDeps(dao=dao_no_events, pool=fnv_pool)
    )
    assert list((out1 / "F1").glob("*.txt")) == []

    dao_no_wells = CustomFnvMock(
        cumwat=pd.DataFrame(columns=["field", "uwi", "cumwat"]),
        layers=pd.DataFrame({"cid": ["R1"], "layer_name": ["L1"]}),
    )
    out2 = tmp_path / "no_wells"
    await fnv_report(
        _make_task(), out2, FnvDeps(dao=dao_no_wells, pool=fnv_pool)
    )
    assert list((out2 / "F1").glob("*.txt")) == []
    assert (tmp_path / "no_wells.zip").is_file()


@pytest.mark.asyncio
async def test_fnv_report_archives_log_and_reraises_on_error(
    tmp_path: Path, fnv_pool: ProcessPoolManager
) -> None:
    _bind_log_context()
    dao = CustomFnvMock(
        cumwat=pd.DataFrame(columns=["field", "uwi", "cumwat"]),
        layers=pd.DataFrame(columns=["cid", "layer_name"]),
        fail_on="cumwat",
    )
    out = tmp_path / "failed"
    with pytest.raises(ExceptionGroup) as exc_info:
        await fnv_report(_make_task(), out, FnvDeps(dao=dao, pool=fnv_pool))
    assert _error_message(exc_info.value) == "boom in cumwat"

    archive = tmp_path / "failed.zip"
    assert archive.is_file()
    with zipfile.ZipFile(archive) as zf:
        assert "F1/fnv.log" in zf.namelist()
        log_text = zf.read("F1/fnv.log").decode("utf-8")
        assert "boom in cumwat" in log_text


def test_calculate_fnv_handles_many_wells_with_deep_intervals() -> None:
    n_wells = 50
    uwis = [f"W{i:03d}" for i in range(n_wells)]
    poro = pd.DataFrame(
        {
            "uwi": uwis,
            "layer_name": ["L1"] * n_wells,
            "cid": ["R1"] * n_wells,
            "xcoord": [float(i * 100) for i in range(n_wells)],
            "ycoord": [100.0] * n_wells,
            "ktop": [1000.0] * n_wells,
            "kbot": [1200.0] * n_wells,  # 20,000 cm grid per well
            "poro": [0.2] * n_wells,
            "knas": [0.5] * n_wells,
            "h": [5.0] * n_wells,
        }
    )
    events = pd.DataFrame(
        {
            "uwi": uwis,
            "date_op": [datetime(2020, 1, 1)] * n_wells,
            "type_action": ["PERFORATION"] * n_wells,
            "top": [1000.0] * n_wells,
            "base": [1200.0] * n_wells,
            "prof": [0.0] * n_wells,
        }
    )
    inj = pd.DataFrame(
        {
            "uwi": uwis,
            "dat_rep": [datetime(2021, 1, 1)] * n_wells,
            "water": [500.0] * n_wells,
        }
    )
    data = FnvFieldData(
        field_name="BIG",
        well_names=pd.DataFrame(
            {"field": [1] * n_wells, "uwi": uwis, "cumwat": [500.0] * n_wells}
        ),
        layers=pd.DataFrame({"cid": ["R1"], "layer_name": ["L1"]}),
        poro=poro,
        events=events,
        monthly_inj=inj,
    )

    result = calculate_fnv(data, min_radius=0.0, as_of_date=date(2025, 1, 1))
    assert result.wells_with_profiles == n_wells
    contours = result.layer_contours[("R1", "L1")]
    assert len(contours) == n_wells
    assert all(
        isinstance(c, np.ndarray) and c.shape == (51, 2) for c in contours
    )


def test_fnv_module_has_only_ascii_identifiers(paths: Paths) -> None:
    fnv_path = (
        paths.base_dir / "app" / "core" / "services" / "reports" / "fnv.py"
    )
    tree = ast.parse(
        fnv_path.read_text(encoding="utf-8"),
        filename=str(fnv_path),
    )
    non_ascii: list[str] = []
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Name):
            names.append(node.id)
        elif isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            names.append(node.name)
        elif isinstance(node, ast.arg):
            names.append(node.arg)
        for name in names:
            if not name.isascii():
                non_ascii.append(name)
    assert non_ascii == []
