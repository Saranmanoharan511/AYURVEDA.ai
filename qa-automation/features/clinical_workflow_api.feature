Feature: Clinical workflow API regression
  Doctor consultation workflow used by the UI.

  @clinical @api @regression
  Scenario: Doctor completes consultation intake and prescription flow
    Given the patient and doctor API clients are authenticated
    When the patient books a consultation for the doctor workflow
    Then the workflow response status is 201
    When the doctor starts the consultation
    Then the workflow response status is 200
    When the doctor completes the consultation
    Then the workflow response status is 200
    When the doctor saves intake data
    Then the workflow response status is 200
    When the doctor adds a prescription
    Then the workflow response status is 201
    When the doctor deletes the prescription
    Then the workflow response status is 204
