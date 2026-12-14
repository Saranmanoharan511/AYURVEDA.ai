Feature: Doctor schedule API smoke
  Doctor day appointment lookup used by the dashboard.

  @doctor @api @smoke
  Scenario: Doctor can fetch appointments for a date
    Given a doctor user with valid credentials
    When the user logs in with expected role doctor
    Then the login response contains access token
    When the doctor calls the appointments day endpoint for today
    Then the response status is 200
    And the response is a list
