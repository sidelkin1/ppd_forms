from .compensation import compensation_report
from .fnv import fnv_report
from .inj_loss import inj_loss_report
from .isobar import isobar_report
from .matbal import matbal_report
from .matrix import matrix_report
from .mmb import mmb_report
from .oil_loss import oil_loss_report
from .opp_per_year import opp_per_year_report
from .owc_resp import (
    generate_owc_resp_files,
    owc_resp_report,
    prepare_owc_resp_data,
    to_well_test_result,
)
from .profile import profile_report
from .prolong import prolong_report
from .well_test import generate_well_test_report, well_test_report
