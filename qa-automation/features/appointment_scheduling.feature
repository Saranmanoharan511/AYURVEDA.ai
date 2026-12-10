Feature: Doctor consultations and appointment scheduling
  As a doctor
  I want to view and manage consultations
  So that I can schedule meetings and track appointment status

  @smoke @ui @regression
  Scenario: Doctor views consultations and filters by status
    Given I am logged in as a doctor
    When I view the consultations list
    Then I should see consultation cards or an empty state
    When I filter consultations by "waiting"
    Then the consultations list should update

  @ui @regression
  Scenario: Doctor opens the schedule meeting window
    Given I am logged in as a doctor
    When I look for a consultation awaiting scheduling
    Then I should be able to open the schedule meeting window
    And the window should ask for date, time, timezone and meeting URL
