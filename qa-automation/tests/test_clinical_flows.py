"""
Binds Gherkin features to pytest. Run with:
    pytest tests/test_clinical_flows.py -m ui
"""

from pytest_bdd import scenarios

scenarios("../features/doctor_login.feature")
scenarios("../features/appointment_scheduling.feature")
scenarios("../features/ai_chat.feature")
