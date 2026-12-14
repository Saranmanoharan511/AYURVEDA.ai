from pytest_bdd import scenarios

from step_defs.auth_api_steps import *  # noqa: F401,F403
from step_defs.doctor_schedule_steps import *  # noqa: F401,F403

scenarios("../features/doctor_schedule_api_smoke.feature")
