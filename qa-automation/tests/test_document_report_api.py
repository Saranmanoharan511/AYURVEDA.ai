from pytest_bdd import scenarios

from step_defs.clinical_workflow_steps import *  # noqa: F401,F403
from step_defs.document_report_steps import *  # noqa: F401,F403

scenarios("../features/document_report_api.feature")
