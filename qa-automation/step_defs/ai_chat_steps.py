"""Step definitions: ai_chat.feature"""

import pytest
from pytest_bdd import given, when, then, parsers


@given("I am logged in as a doctor")
def logged_in_doctor(doctor_dashboard):
    assert doctor_dashboard.is_displayed(doctor_dashboard.PAGE_TITLE)


@when("I open the AI chat")
def open_chat(doctor_dashboard):
    doctor_dashboard.open_ai_chat()


@when(parsers.parse('I ask "{question}"'))
def ask_question(doctor_dashboard, question):
    chat = doctor_dashboard.open_ai_chat() if not hasattr(doctor_dashboard, "_chat") else doctor_dashboard._chat
    doctor_dashboard._chat = chat
    reply = chat.send_message(question)
    doctor_dashboard._last_reply = reply


@then("I should receive an AI response")
def assert_reply(doctor_dashboard):
    reply = getattr(doctor_dashboard, "_last_reply", "")
    assert reply.strip(), "Expected a non-empty AI response"


@then("the response should not be empty")
def assert_not_empty(doctor_dashboard):
    assert getattr(doctor_dashboard, "_last_reply", "").strip()


@then("the response should cite its sources")
def assert_sources(doctor_dashboard):
    chat = doctor_dashboard._chat
    # Sources section or SQL/RAG tool usage should be present for data questions
    reply = getattr(doctor_dashboard, "_last_reply", "")
    sources = chat.last_assistant_sources()
    has_source_marker = "Source" in reply or bool(sources)
    assert has_source_marker, f"Response did not cite sources: {reply[:200]}"


@when("I minimize the chat")
def minimize_chat(doctor_dashboard):
    doctor_dashboard._chat.minimize()


@then("the chat should be minimized")
def assert_minimized(doctor_dashboard):
    assert doctor_dashboard._chat.is_minimized()


@when("I restore the chat")
def restore_chat(doctor_dashboard):
    doctor_dashboard._chat.restore()


@then("my previous conversation should still be visible")
def assert_history_kept(doctor_dashboard):
    chat = doctor_dashboard._chat
    assert chat.assistant_message_count() >= 1, "Chat history was lost after restore"


@then("the follow-up response should only reference that patient")
def assert_patient_scoped(doctor_dashboard):
    reply = getattr(doctor_dashboard, "_last_reply", "")
    # The response should mention the resolved client id or patient context
    assert "AYU-000001" in reply or "Saran" in reply, \
        f"Follow-up was not scoped to the patient: {reply[:200]}"
