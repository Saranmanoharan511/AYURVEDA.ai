from pytest_bdd import scenarios

from step_defs.auth_api_steps import *  # noqa: F401,F403

scenarios("../features/auth_api_smoke.feature")
