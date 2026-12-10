from pydantic import NonNegativeFloat, PositiveInt
from pydantic_settings import BaseSettings


class WellTestDefaults(BaseSettings):
    """Дефолтные параметры отчёта ГДИС из ``reports.yaml``."""

    gtm_period: PositiveInt
    gdis_period: PositiveInt
    radius: NonNegativeFloat
