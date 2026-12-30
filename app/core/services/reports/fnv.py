import asyncio
import logging
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from shutil import make_archive

import aiofiles
import numpy as np
import pandas as pd

from app.core.models.dto import TaskFNV, UneftFieldDB
from app.core.services.reports.log.bound import BoundLogger
from app.core.services.reports.log.context import LogContext
from app.core.utils.process_pool import ProcessPoolManager
from app.infrastructure.db.dao.sql.reporters import FnvReporter

"""
Немного переработанная версия пакета
https://github.com/TsepelevVP/PyOraFNV
.. commit:: a272d8d Добавлен отчет ФНВ
.. commit:: e59d265 Добавлены тесты
.. commit:: 49632e9 Исправлена ошибка с PERFORATION и GDI на одну дату
"""

_LOG_SEPARATOR = "-" * 160
_ORIGIN_DATE = "1900-01-01"
_CONTOUR_STEPS = 50
_CONTOUR_ANGLES = np.arange(_CONTOUR_STEPS + 1, dtype=np.float64) * (
    2.0 * np.pi / _CONTOUR_STEPS
)
_UNIT_COS = np.cos(_CONTOUR_ANGLES)
_UNIT_SIN = np.sin(_CONTOUR_ANGLES)


class FnvException(Exception):
    pass


@dataclass(frozen=True, slots=True)
class FnvDeps:
    dao: FnvReporter
    pool: ProcessPoolManager


@dataclass(frozen=True, slots=True)
class FnvLogEntry:
    level: int
    message: str


@dataclass(frozen=True, slots=True)
class FnvFieldData:
    field_name: str
    well_names: pd.DataFrame
    layers: pd.DataFrame
    poro: pd.DataFrame
    events: pd.DataFrame
    monthly_inj: pd.DataFrame


@dataclass(frozen=True, slots=True)
class FnvResult:
    layer_contours: dict[tuple[str, str], list[np.ndarray]]
    wells_with_profiles: int
    logs: list[FnvLogEntry]


@dataclass(slots=True)
class _WellProfile:
    hmin: int
    hmax: int
    layer_name: np.ndarray
    cid: np.ndarray
    xcoord: np.ndarray
    ycoord: np.ndarray
    poro: np.ndarray
    h_eff: np.ndarray


def _log(
    logs: list[FnvLogEntry], level: int, template: str, *args: object
) -> None:
    message = template % args if args else template
    logs.append(FnvLogEntry(level=level, message=message))


def _index_frames_by_uwi(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    if df.empty or "uwi" not in df.columns:
        return {}
    return {
        str(uwi): group.drop(columns=["uwi"]).reset_index(drop=True)
        for uwi, group in df.groupby("uwi", sort=False)
    }


def _index_inj_by_uwi(
    df: pd.DataFrame,
) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    if df.empty or "uwi" not in df.columns:
        return {}
    all_dates = pd.to_datetime(df["dat_rep"]).to_numpy(dtype="datetime64[ns]")
    all_waters = df["water"].fillna(0.0).to_numpy(dtype=np.float64)
    indexed: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for uwi, positions in df.groupby("uwi", sort=False).indices.items():
        dates = all_dates[positions]
        waters = all_waters[positions]
        valid = ~np.isnat(dates)
        dates = dates[valid]
        waters = waters[valid]
        order = np.argsort(dates, kind="mergesort")
        indexed[str(uwi)] = (dates[order], waters[order])
    return indexed


def _sum_interval_water(
    inj: tuple[np.ndarray, np.ndarray] | None,
    date_from: str,
    date_to: str,
) -> float:
    if inj is None:
        return 0.0
    dates, waters = inj
    lo = int(
        np.searchsorted(dates, np.datetime64(date_from, "ns"), side="left")
    )
    hi = int(np.searchsorted(dates, np.datetime64(date_to, "ns"), side="left"))
    if hi <= lo:
        return 0.0
    return float(waters[lo:hi].sum())


def _depth_slice(hmin: int, size: int, top: int, base: float) -> slice:
    start = max(0, top - hmin)
    stop = min(size, math.ceil(base) - hmin)
    if start >= stop:
        return slice(0, 0)
    return slice(start, stop)


def _build_properties(poro: pd.DataFrame) -> _WellProfile:
    ktop = poro["ktop"].mul(100).fillna(0).astype("int").to_numpy()
    kbot = poro["kbot"].mul(100).fillna(0).astype("int").to_numpy()
    hmin = int(ktop.min())
    hmax = int(kbot.max())
    # не нужен hmax+1, т.к. интервал определяется минимальной глубиной
    size = max(0, hmax - hmin)

    layer_name = np.full(size, "", dtype=object)
    cid = np.full(size, None, dtype=object)
    xcoord = np.full(size, np.nan, dtype=np.float64)
    ycoord = np.full(size, np.nan, dtype=np.float64)
    poro_arr = np.full(size, np.nan, dtype=np.float64)
    h_eff = np.zeros(size, dtype=np.float64)

    x_vals = poro["xcoord"].to_numpy(dtype=np.float64, na_value=np.nan)
    y_vals = poro["ycoord"].to_numpy(dtype=np.float64, na_value=np.nan)
    p_vals = poro["poro"].to_numpy(dtype=np.float64, na_value=np.nan)
    h_vals = poro["h"].to_numpy(dtype=np.float64, na_value=0.0)

    for t, b, lname, cid_val, xv, yv, pv, hv in zip(
        ktop,
        kbot,
        poro["layer_name"].to_numpy(),
        poro["cid"].to_numpy(),
        x_vals,
        y_vals,
        p_vals,
        h_vals,
    ):
        sl = _depth_slice(hmin, size, int(t), int(b))
        layer_name[sl] = lname
        cid[sl] = cid_val
        xcoord[sl] = xv
        ycoord[sl] = yv
        poro_arr[sl] = pv
        h_eff[sl] = hv

    return _WellProfile(
        hmin=hmin,
        hmax=hmax,
        layer_name=layer_name,
        cid=cid,
        xcoord=xcoord,
        ycoord=ycoord,
        poro=poro_arr,
        h_eff=h_eff,
    )


def _apply_event_row(
    profile: _WellProfile,
    date_cols: dict[str, np.ndarray],
    last_perf: np.ndarray,
    column_is_gdi: bool,
    row: tuple[str, str, int, int, float],
    logs: list[FnvLogEntry],
) -> tuple[bool, np.ndarray]:
    date_op, type_action, top, base_int, prof = row
    size = len(profile.layer_name)
    # в ГДИ часто негерметы обозначают интервалом с одинаковыми глубинами
    base: float = top + 0.1 if top == base_int else base_int
    sl = _depth_slice(profile.hmin, size, top, base)

    if date_op not in date_cols:
        if type_action == "GDI":
            date_cols[date_op] = np.zeros(size, dtype=np.float64)
            column_is_gdi = True
        else:
            date_cols[date_op] = last_perf.copy()
            column_is_gdi = False

    if column_is_gdi:
        if type_action == "GDI":
            date_cols[date_op][sl] = prof / (base - top)
    elif type_action == "PERFORATION":
        date_cols[date_op][sl] = 1.0
        last_perf = date_cols[date_op].copy()
    elif type_action == "SQUEEZE":
        date_cols[date_op][sl] = 0.0
        last_perf = date_cols[date_op].copy()

    log_layers = pd.unique(profile.layer_name[sl])
    ignore_flag = (
        "*ignore* " if (column_is_gdi != (type_action == "GDI")) else ""
    )
    _log(
        logs,
        logging.INFO,
        "Событие: %s (%s - %s): %s%s %s %s",
        date_op,
        top,
        base,
        ignore_flag,
        type_action,
        "" if not prof else int(prof * 100),
        log_layers,
    )
    return column_is_gdi, last_perf


def _fill_events(
    profile: _WellProfile,
    events: pd.DataFrame,
    as_of_date: date,
    logs: list[FnvLogEntry],
) -> dict[str, np.ndarray]:
    size = len(profile.layer_name)
    cutoff = as_of_date.strftime("%Y-%m-%d")
    last_perf = np.zeros(size, dtype=np.float64)
    date_cols: dict[str, np.ndarray] = {
        _ORIGIN_DATE: np.zeros(size, dtype=np.float64)
    }
    # флаг для обработки совпадения дат GDI и PERFORATION/SQUEEZE:
    # заносим только первый встретившийся тип, второй игнорируем
    column_is_gdi = False

    if not events.empty:
        dates = (
            pd.to_datetime(events["date_op"])
            .dt.strftime("%Y-%m-%d")
            .to_numpy()
        )
        actions = events["type_action"].to_numpy()
        tops = events["top"].mul(100).fillna(0).astype("int").to_numpy()
        bases = events["base"].mul(100).fillna(0).astype("int").to_numpy()
        profs = events["prof"].to_numpy(dtype=np.float64, na_value=0.0) * 0.01

        for date_op, action, top, base_int, prof in zip(
            dates, actions, tops, bases, profs
        ):
            if not isinstance(date_op, str) or date_op > cutoff:
                continue
            column_is_gdi, last_perf = _apply_event_row(
                profile,
                date_cols,
                last_perf,
                column_is_gdi,
                (date_op, str(action), int(top), int(base_int), prof),
                logs,
            )

    # последний столбец с датой отсечки нужен для последнего интервала закачки
    date_cols[cutoff] = np.zeros(size, dtype=np.float64)
    return date_cols


def _normalize_profiles(date_cols: dict[str, np.ndarray]) -> None:
    for values in date_cols.values():
        total = float(values.sum())
        if total == 0.0:
            values.fill(0.0)
        else:
            values /= total


def _calc_injection(
    uwi: str,
    profile: _WellProfile,
    date_cols: dict[str, np.ndarray],
    inj: tuple[np.ndarray, np.ndarray] | None,
    logs: list[FnvLogEntry],
) -> np.ndarray:
    size = len(profile.layer_name)
    md_min = profile.hmin / 100 if size else float("nan")
    md_max = (profile.hmax - 1) / 100 if size else float("nan")
    _log(logs, logging.INFO, _LOG_SEPARATOR)
    _log(
        logs,
        logging.INFO,
        "Создан профиль долей закачки: %s (%s - %s)",
        uwi,
        md_min,
        md_max,
    )
    _log(logs, logging.INFO, _LOG_SEPARATOR)

    col_names = list(date_cols.keys())
    total = np.zeros(size, dtype=np.float64)
    for idx in range(len(col_names) - 1):
        date_from = col_names[idx]
        date_to = col_names[idx + 1]
        totwat = _sum_interval_water(inj, date_from, date_to)
        period = date_cols[date_from] * totwat
        total += period
        active_layers = pd.unique(profile.layer_name[period != 0])
        _log(
            logs,
            logging.INFO,
            "%s Закачка (%s - %s) : %.0f, по профилю : %.0f %s",
            uwi,
            date_from,
            date_to,
            totwat,
            float(period.sum()),
            active_layers,
        )

    _log(logs, logging.INFO, _LOG_SEPARATOR)
    _log(
        logs,
        logging.INFO,
        "%s Всего закачка по профилям: %s",
        uwi,
        float(total.sum()),
    )
    nonzero_mask = (profile.layer_name != "") & (total > 0)
    _log(
        logs,
        logging.DEBUG,
        "%s Ненулевых интервалов закачки: %s (сумма: %.3f)",
        uwi,
        int(nonzero_mask.sum()),
        float(total[nonzero_mask].sum()),
    )
    return total


def _calc_radius(
    uwi: str,
    profile: _WellProfile,
    total: np.ndarray,
    logs: list[FnvLogEntry],
) -> pd.DataFrame:
    df = pd.DataFrame(
        {
            "layer_name": profile.layer_name,
            "cid": profile.cid,
            "xcoord": profile.xcoord,
            "ycoord": profile.ycoord,
            "total": total,
            "poro": profile.poro,
            "h_eff": profile.h_eff,
        }
    )
    layers_radius = df.groupby(["layer_name"]).agg(
        {
            "cid": "first",
            "xcoord": "first",
            "ycoord": "first",
            "total": "sum",
            "poro": "mean",
            "h_eff": "mean",
        }
    )
    with np.errstate(divide="ignore", invalid="ignore"):
        layers_radius["radius"] = np.sqrt(
            layers_radius["total"].astype("float64")
            / (
                np.pi
                * layers_radius["poro"].astype("float64")
                * layers_radius["h_eff"].astype("float64")
            )
        )
    layers_radius = (
        layers_radius.infer_objects().replace([np.inf, -np.inf], 0).fillna(0)
    )
    _log(logs, logging.INFO, _LOG_SEPARATOR)
    _log(logs, logging.INFO, "%s Радиусы ФНВ по пластам:", uwi)
    _log(logs, logging.INFO, "\n%s", layers_radius.to_string())
    return layers_radius


def _calc_contours(
    uwi: str,
    layers_radius: pd.DataFrame,
    min_radius: float,
    logs: list[FnvLogEntry],
) -> dict[str, np.ndarray]:
    contours: dict[str, np.ndarray] = {}
    _log(logs, logging.INFO, _LOG_SEPARATOR)
    for layer_name, row in layers_radius.iterrows():
        r = float(row["radius"])
        x = float(row["xcoord"])
        y = float(row["ycoord"])
        if r > min_radius:
            contours[str(layer_name)] = np.column_stack(
                (r * _UNIT_COS + x, r * _UNIT_SIN + y)
            )
            _log(
                logs,
                logging.INFO,
                "%s Круг для %s : (%s - %s) R = %s",
                uwi,
                layer_name,
                x,
                y,
                r,
            )
    return contours


def _process_well(
    uwi: str,
    poro: pd.DataFrame | None,
    events: pd.DataFrame | None,
    inj: tuple[np.ndarray, np.ndarray] | None,
    min_radius: float,
    as_of_date: date,
    logs: list[FnvLogEntry],
) -> dict[str, np.ndarray]:
    _log(logs, logging.INFO, _LOG_SEPARATOR)
    _log(logs, logging.INFO, ">>> Скважина: %s", uwi)
    _log(logs, logging.INFO, "Пористость: %s", uwi)
    if poro is None or poro.empty:
        raise FnvException("нет пористости")
    _log(logs, logging.INFO, "\n%s", poro.to_string())
    _log(logs, logging.INFO, "События: %s", uwi)

    profile = _build_properties(poro)
    well_events = events if events is not None else pd.DataFrame()
    date_cols = _fill_events(profile, well_events, as_of_date, logs)
    _normalize_profiles(date_cols)
    total = _calc_injection(uwi, profile, date_cols, inj, logs)
    layers_radius = _calc_radius(uwi, profile, total, logs)
    contours = _calc_contours(uwi, layers_radius, min_radius, logs)
    _log(logs, logging.INFO, "%s Созданы контуры ФНВ", uwi)
    return contours


def _assemble_layer_contours(
    layers: pd.DataFrame,
    well_contours: list[dict[str, np.ndarray]],
) -> dict[tuple[str, str], list[np.ndarray]]:
    if layers.empty:
        return {}
    unique_layers = sorted(
        {
            (str(cid), str(layer_name))
            for cid, layer_name in zip(
                layers["cid"].to_numpy(), layers["layer_name"].to_numpy()
            )
            if pd.notna(cid) and pd.notna(layer_name)
        }
    )
    result: dict[tuple[str, str], list[np.ndarray]] = {}
    for cid, layer_name in unique_layers:
        contours = [wc[layer_name] for wc in well_contours if layer_name in wc]
        if contours:
            result[(cid, layer_name)] = contours
    return result


async def _load_field_data(
    dao: FnvReporter, field: UneftFieldDB, alternative: bool
) -> FnvFieldData:
    async with asyncio.TaskGroup() as tg:
        cumwat_task = tg.create_task(dao.cumwat(field.id))
        layers_task = tg.create_task(dao.layers(field.id))
    well_names = cumwat_task.result()
    layers = layers_task.result()

    uwis = well_names["uwi"].tolist() if not well_names.empty else []
    async with asyncio.TaskGroup() as tg:
        poro_task = tg.create_task(dao.poro(alternative, uwis))
        events_task = tg.create_task(dao.events(alternative, uwis))
        inj_task = tg.create_task(dao.monthly_inj(uwis))

    return FnvFieldData(
        field_name=field.name,
        well_names=well_names,
        layers=layers,
        poro=poro_task.result(),
        events=events_task.result(),
        monthly_inj=inj_task.result(),
    )


def _flush_logs(logger: BoundLogger, logs: list[FnvLogEntry]) -> None:
    for entry in logs:
        logger.log(entry.level, "%s", entry.message)


async def _save_contours(
    path: Path,
    layer_contours: dict[tuple[str, str], list[np.ndarray]],
) -> None:
    for (cid, layer_name), contours in layer_contours.items():
        fname = (path / f"{cid}_{layer_name}").with_suffix(".txt")
        async with aiofiles.open(fname, "w", newline="\r\n") as file:
            await file.write("/\n")
            for contour in contours:
                await file.writelines(
                    f"{pointx:.3f} {pointy:.3f}\n"
                    for pointx, pointy in contour
                )
                await file.write("/\n")


def calculate_fnv(
    data: FnvFieldData,
    min_radius: float,
    as_of_date: date,
) -> FnvResult:
    """Рассчитать контуры ФНВ и буфер диагностических логов по месторождению.

    Предусловия:
    - ``data.events`` должна быть предварительно отсортирована по каждому
      ``uwi`` в порядке ``(date_op ASC, type_action DESC)``, а значения
      ``type_action`` — нормализованы к ``"PERFORATION"``, ``"SQUEEZE"`` или
      ``"GDI"``.
    - События и закачка позже ``as_of_date`` в расчёт не попадают.
    - Входные ``DataFrame`` не мутируются.
    """
    logs: list[FnvLogEntry] = []
    _log(
        logs,
        logging.INFO,
        "Скважин в ППД: %s Накопленная закачка: от %s м3 до %s м3",
        data.well_names["uwi"].count(),
        data.well_names["cumwat"].min(),
        data.well_names["cumwat"].max(),
    )

    poro_by_uwi = _index_frames_by_uwi(data.poro)
    events_by_uwi = _index_frames_by_uwi(data.events)
    inj_by_uwi = _index_inj_by_uwi(data.monthly_inj)

    well_contours: list[dict[str, np.ndarray]] = []
    for uwi_val in data.well_names["uwi"].to_numpy():
        uwi = str(uwi_val)
        try:
            contours = _process_well(
                uwi,
                poro_by_uwi.get(uwi),
                events_by_uwi.get(uwi),
                inj_by_uwi.get(uwi),
                min_radius,
                as_of_date,
                logs,
            )
            well_contours.append(contours)
        except FnvException as error:
            _log(
                logs,
                logging.ERROR,
                "Не обработана скважина: %s : %s",
                uwi,
                error,
            )

    layer_contours = _assemble_layer_contours(data.layers, well_contours)
    wells_with_profiles = len(well_contours)
    _log(logs, logging.INFO, _LOG_SEPARATOR)
    _log(
        logs,
        logging.WARNING,
        "%s: скважин с профилями: %s",
        data.field_name,
        wells_with_profiles,
    )
    return FnvResult(
        layer_contours=layer_contours,
        wells_with_profiles=wells_with_profiles,
        logs=logs,
    )


async def fnv_report(task: TaskFNV, path: Path, deps: FnvDeps) -> None:
    result_path = path / task.field.name
    # каталог создаём до try: иначе ошибка mkdir уйдёт в finally и
    # make_archive упадёт с FileNotFoundError, затерев исходный traceback
    result_path.mkdir(parents=True, exist_ok=True)
    try:
        with LogContext(str(result_path), result_path / "fnv.log") as logger:
            try:
                await logger.awarning("Start")
                await logger.awarning("Field = %s", task.field.name)
                await logger.awarning("Min radius = %s", task.min_radius)
                await logger.awarning("Alternative = %s", task.alternative)
                field_data = await _load_field_data(
                    deps.dao, task.field, task.alternative
                )
                result = await deps.pool.run(
                    calculate_fnv,
                    field_data,
                    task.min_radius,
                    date.today(),
                )
                await asyncio.to_thread(_flush_logs, logger, result.logs)
                await _save_contours(result_path, result.layer_contours)
                await logger.ainfo(_LOG_SEPARATOR)
                await logger.awarning("Сохранено в %s", result_path)
                await logger.awarning("Finish")
            except Exception:
                # лог с трейсбеком остаётся в архиве, но задача должна
                # упасть - иначе ошибка не видна в интерфейсе
                await logger.aexception(
                    "Ошибка во время обработки месторождения %s",
                    task.field.name,
                )
                raise
    finally:
        await asyncio.to_thread(make_archive, str(path), "zip", root_dir=path)
