from functools import lru_cache

from app.common.config.main import get_paths
from app.common.parsers import read_config, read_config_map
from app.core.config.models.app import AppSettings
from app.core.config.models.mmb import MmbSettings
from app.core.config.models.well_test import WellTestDefaults


@lru_cache
def get_app_settings() -> AppSettings:
    return AppSettings()  # type: ignore[call-arg]


@lru_cache
def get_mmb_settings() -> MmbSettings:
    paths = get_paths()
    mmb_config = read_config(paths.mmb_config)
    return MmbSettings(
        params=mmb_config["parameters"], press_tol=mmb_config["press_tol"]
    )


@lru_cache
def get_well_test_defaults() -> WellTestDefaults:
    """Дефолтные параметры ГДИС (``gtm_period`` и др.) из reports.yaml."""
    reports = read_config_map(get_paths().report_config, "path")
    well_test = reports["well_test"]
    return WellTestDefaults(
        gtm_period=well_test["gtm_period"]["value"],
        gdis_period=well_test["gdis_period"]["value"],
        radius=well_test["radius"]["value"],
    )
