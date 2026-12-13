from pytest_bdd import scenarios

from step_defs.ui_auth_steps import *  # noqa: F401,F403
from step_defs.ui_booking_steps import *  # noqa: F401,F403
from step_defs.db_steps import *  # noqa: F401,F403

scenarios("../features/ui_booking_smoke.feature")
