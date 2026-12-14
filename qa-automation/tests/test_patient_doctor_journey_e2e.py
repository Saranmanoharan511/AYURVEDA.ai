from pytest_bdd import scenarios

from step_defs.clinical_workflow_steps import *  # noqa: F401,F403
from step_defs.db_steps import *  # noqa: F401,F403
from step_defs.e2e_steps import *  # noqa: F401,F403
from step_defs.ui_auth_steps import *  # noqa: F401,F403
from step_defs.ui_booking_steps import *  # noqa: F401,F403
from step_defs.ui_doctor_steps import *  # noqa: F401,F403

scenarios("../features/patient_doctor_journey_e2e.feature")
