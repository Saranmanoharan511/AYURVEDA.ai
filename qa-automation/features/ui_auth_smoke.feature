Feature: UI authentication smoke
  Public landing role tabs and role login/dashboard smoke.

  @AGM-101 @auth @ui @smoke
  Scenario: Public landing role tabs switch login context
    Given the public landing page is open
    When I select the Doctor role tab
    Then the login title is "Doctor Login"
    When I select the Patient role tab
    Then the login title is "Patient Login"

  @AGM-101 @auth @ui @smoke
  Scenario Outline: Role can login and reach dashboard
    Given the public landing page is open
    When I select the <role> role tab
    And I login with valid <role> credentials
    Then the <role> dashboard is displayed

    Examples:
      | role    |
      | patient |
      | doctor  |
