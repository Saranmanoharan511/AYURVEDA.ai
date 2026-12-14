Feature: Patient-doctor consultation E2E journey
  Patient books through the UI, doctor completes through the UI,
  clinical data is saved, and patient views the outcome.

  @e2e @ui @regression
  Scenario: Patient books, doctor completes, patient views summary
    Given the patient browser session is authenticated
    When I open the patient dashboard
    And I open the consultation booking tab
    And I select an available booking date
    And I choose a session and enter booking details
    And I confirm the booking
    Then the booking modal is closed
    And the consultation appears in history
    And the booking is persisted in the database
    When the E2E booking details are captured for the doctor workflow
    And the doctor browser session is authenticated
    And I open the doctor dashboard
    And I open the patient directory
    And I search for the booked patient
    And I open the booked patient profile
    And I select the booked consultation
    And I start the consultation from the UI
    And I end the consultation from the UI
    Then the consultation status is completed in the UI
    And the consultation summary is visible
    When the doctor saves intake data
    Then the workflow response status is 200
    When the doctor adds a prescription
    Then the workflow response status is 201
    When the patient browser session is authenticated
    And I open the patient dashboard
    And I open the completed consultation from history
    Then the patient sees the consultation completed
    And the patient sees the intake summary
    And the patient sees the prescription in the summary
