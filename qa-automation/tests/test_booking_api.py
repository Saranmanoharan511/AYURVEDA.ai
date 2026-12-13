from pytest_bdd import scenarios

from step_defs.auth_api_steps import *  # noqa: F401,F403
from step_defs.booking_api_steps import *  # noqa: F401,F403
from step_defs.db_steps import *  # noqa: F401,F403

scenarios("../features/booking_api.feature")
