from enum import Enum


class OfmTableName(str, Enum):
    report = "report"
    profile = "profile"


class ExcelTableName(str, Enum):
    ns_ppd = "ns_ppd"
    ns_oil = "ns_oil"
    inj_db = "inj_db"
    neighbs = "neighbs"
    gdis = "gdis"


class UtilsTableName(str, Enum):
    field = "field"
    reservoir = "reservoir"
    layer = "layer"
    gtm = "gtm"


class InitTable(str, Enum):
    field_replace = "field_replace"
    reservoir_replace = "reservoir_replace"
    layer_replace = "layer_replace"
    gtm_replace = "gtm_replace"
    monthly_report = "monthly_report"
    well_profile = "well_profile"
    inj_well_database = "inj_well_database"
    neighborhood = "neighborhood"
    new_strategy_inj = "new_strategy_inj"
    new_strategy_oil = "new_strategy_oil"
    well_test = "well_test"
