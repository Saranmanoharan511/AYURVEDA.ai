from pytest_bdd import scenarios

from step_defs.booking_api_steps import *  # noqa: F401,F403
from step_defs.ui_doctor_steps import *  # noqa: F401,F403

scenarios("../features/doctor_consultation_ui.feature")
