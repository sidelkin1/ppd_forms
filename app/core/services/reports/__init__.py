from .compensation import compensation_report
from .fnv import FnvDeps, fnv_report
from .inj_loss import InjLossDeps, inj_loss_report
from .isobar import IsobarDeps, isobar_report
from .matbal import MatbalDeps, matbal_report
from .matrix import MatrixDeps, matrix_report
from .mmb import MmbDeps, mmb_report
from .oil_loss import OilLossDeps, oil_loss_report
from .opp_per_year import OppPerYearDeps, opp_per_year_report
from .owc_resp import (
    OwcRespDeps,
    OwcRespTemplates,
    generate_owc_resp_files,
    owc_resp_report,
)
from .profile import ProfileDeps, profile_report
from .prolong import ProlongDeps, prolong_report
from .well_test import (
    WellTestDeps,
    WellTestReportDeps,
    WellTestSettings,
    generate_well_test_report,
    well_test_report,
)

__all__ = (
    "FnvDeps",
    "InjLossDeps",
    "IsobarDeps",
    "MatbalDeps",
    "MatrixDeps",
    "MmbDeps",
    "OilLossDeps",
    "OppPerYearDeps",
    "OwcRespDeps",
    "OwcRespTemplates",
    "ProfileDeps",
    "ProlongDeps",
    "WellTestDeps",
    "WellTestReportDeps",
    "WellTestSettings",
    "compensation_report",
    "fnv_report",
    "generate_owc_resp_files",
    "generate_well_test_report",
    "inj_loss_report",
    "isobar_report",
    "matbal_report",
    "matrix_report",
    "mmb_report",
    "oil_loss_report",
    "opp_per_year_report",
    "owc_resp_report",
    "profile_report",
    "prolong_report",
    "well_test_report",
)
