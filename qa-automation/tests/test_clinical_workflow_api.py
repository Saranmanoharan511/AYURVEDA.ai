from pytest_bdd import scenarios

from step_defs.clinical_workflow_steps import *  # noqa: F401,F403

scenarios("../features/clinical_workflow_api.feature")
