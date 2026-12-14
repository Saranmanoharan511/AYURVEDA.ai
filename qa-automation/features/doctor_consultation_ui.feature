Feature: Doctor consultation UI regression
  Doctor completes a booked consultation from the UI.

  @doctor @ui @regression
  Scenario: Doctor starts and completes a consultation
    Given the patient API client is authenticated
    And the doctor browser session is authenticated
    When the patient books a consultation for the UI workflow
    Then the UI booking status is 201
    When I open the doctor dashboard
    And I open the patient directory
    And I search for the booked patient
    And I open the booked patient profile
    And I select the booked consultation
    And I start the consultation from the UI
    And I end the consultation from the UI
    Then the consultation status is completed in the UI
    And the consultation summary is visible
