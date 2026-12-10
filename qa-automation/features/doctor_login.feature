Feature: Doctor login
  As a doctor
  I want to log in to the clinical portal
  So that I can access my consultations and AI assistant

  @smoke @ui @regression
  Scenario: Doctor logs in with valid credentials
    Given I am on the doctor login page
    When I enter valid doctor credentials
    And I submit the login form
    Then I should be redirected to the doctor dashboard

  @ui @regression
  Scenario: Doctor login rejects invalid credentials
    Given I am on the doctor login page
    When I enter an invalid password
    And I submit the login form
    Then I should see a login error
    And I should remain on the login page
