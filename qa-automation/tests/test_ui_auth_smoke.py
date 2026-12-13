from pytest_bdd import scenarios

from step_defs.ui_auth_steps import *  # noqa: F401,F403

scenarios("../features/ui_auth_smoke.feature")
