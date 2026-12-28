from typing import TypeVar

from app.core.models.dto import (
    InjWellDatabaseDB,
    MonthlyReportDB,
    NeighborhoodDB,
    NewStrategyInjDB,
    NewStrategyOilDB,
    WellProfileDB,
    WellTestDB,
)
from app.infrastructure.db.mappers.bundle import ReplaceMappers

T = TypeVar("T")


def identity(obj: T) -> T:
    return obj


def normalize_new_strategy_inj(
    obj: NewStrategyInjDB, mappers: ReplaceMappers
) -> NewStrategyInjDB:
    return obj.model_copy(
        update={
            "field": mappers.field[obj.field],
            "well": mappers.well[obj.well],
            "reservoir": mappers.multi_split_reservoir[obj.reservoir],
            "reservoir_neighbs": (
                mappers.multi_split_reservoir[obj.reservoir_neighbs]
                if obj.reservoir_neighbs is not None
                else None
            ),
            "neighbs": (
                mappers.multi_well[obj.neighbs]
                if obj.neighbs is not None
                else None
            ),
        }
    )


def normalize_new_strategy_oil(
    obj: NewStrategyOilDB, mappers: ReplaceMappers
) -> NewStrategyOilDB:
    return obj.model_copy(
        update={
            "field": mappers.field[obj.field],
            "well": mappers.well[obj.well],
            "reservoir_before": mappers.multi_split_reservoir[
                obj.reservoir_before
            ],
            "reservoir_after": mappers.multi_split_reservoir[
                obj.reservoir_after
            ],
            "gtm_name": mappers.gtm[obj.gtm_name],
        }
    )


def normalize_inj_well_database(
    obj: InjWellDatabaseDB, mappers: ReplaceMappers
) -> InjWellDatabaseDB:
    return obj.model_copy(
        update={
            "field": mappers.field[obj.field],
            "well": mappers.well[obj.well],
        }
    )


def normalize_neighborhood(
    obj: NeighborhoodDB, mappers: ReplaceMappers
) -> NeighborhoodDB:
    return obj.model_copy(
        update={
            "field": mappers.field[obj.field],
            "reservoir": mappers.reservoir[obj.reservoir],
            "well": mappers.well_no_branch[obj.well],
            "neighbs": mappers.multi_well_no_branch[obj.neighbs],
        }
    )


def normalize_well_test(
    obj: WellTestDB, mappers: ReplaceMappers
) -> WellTestDB:
    return obj.model_copy(
        update={
            "field": mappers.field[obj.field],
            "well": mappers.well_no_branch[obj.well],
            "reservoir": mappers.multi_split_reservoir[obj.reservoir],
            "layer": (
                mappers.well_test_multi_layer[obj.layer] or None
                if obj.layer is not None
                else None
            ),
        }
    )


def normalize_well_profile(
    obj: WellProfileDB, mappers: ReplaceMappers
) -> WellProfileDB:
    return obj.model_copy(
        update={
            "cid_all": mappers.multi_reservoir[obj.cid_all],
            "cid_layer": (
                mappers.multi_reservoir[obj.cid_layer]
                if obj.cid_layer is not None
                else None
            ),
            "layer": (
                mappers.multi_layer[obj.layer]
                if obj.layer is not None
                else None
            ),
        }
    )


def normalize_monthly_report(
    obj: MonthlyReportDB, mappers: ReplaceMappers
) -> MonthlyReportDB:
    return obj.model_copy(
        update={"cid_all": mappers.multi_reservoir[obj.cid_all]}
    )
