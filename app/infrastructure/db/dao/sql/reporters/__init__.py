from .base import BaseDAO
from .compensation import CompensationReporter
from .fnv import FnvReporter
from .inj_loss import (
    FirstRateInjLossReporter,
    InjLossReporter,
    MaxRateInjLossReporter,
)
from .local import LocalBaseDAO
from .local_isobar import LocalIsobarReporter
from .local_well_test import LocalWellTestReporter
from .matbal import (
    AltFieldMatbalReporter,
    AltWellMatbalReporter,
    FieldMatbalReporter,
    WellMatbalReporter,
)
from .matrix import MatrixReporter
from .mmb import MmbAltReporter, MmbReporter
from .ofm import OfmBaseDAO
from .ofm_isobar import OfmIsobarReporter
from .ofm_well_test import OfmWellTestReporter
from .oil_loss import (
    FirstRateOilLossReporter,
    MaxRateOilLossReporter,
    OilLossReporter,
)
from .opp_per_year import OppPerYearReporter
from .owc_resp import OwcRespReporter
from .well_profile import WellProfileReporter
