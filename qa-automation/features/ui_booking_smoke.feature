Feature: UI consultation booking smoke
  Patient books an in-clinic consultation from the dashboard.

  @AGM-202 @booking @ui @smoke
  Scenario: Patient books a consultation slot from dashboard
    Given the patient browser session is authenticated
    When I open the patient dashboard
    And I open the consultation booking tab
    And I select an available booking date
    And I choose a session and enter booking details
    And I confirm the booking
    Then the booking modal is closed
    And the consultation appears in history
    And the booking is persisted in the database
