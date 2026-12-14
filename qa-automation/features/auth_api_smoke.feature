Feature: Authentication API smoke
  Backend health and role-scoped login/profile checks for QA smoke.

  @AGM-103 @auth @api @smoke
  Scenario: Backend health endpoint is reachable
    When I call the health endpoint
    Then the response status is 200
    And the response status is healthy

  @AGM-103 @auth @api @smoke
  Scenario Outline: Role can login and fetch own profile
    Given a <role> user with valid credentials
    When the user logs in with expected role <role>
    Then the login response contains access token
    When the user calls the <profile_endpoint> endpoint
    Then the response status is 200

    Examples:
      | role    | profile_endpoint             |
      | patient | /api/v1/clinical/patients/me |
      | doctor  | /api/v1/clinical/doctors/me  |

  @auth @api @smoke
  Scenario: Login fails with invalid credentials
    Given a patient user with invalid credentials
    When the user attempts to login
    Then the response status is 401

  @auth @api @smoke
  Scenario: Auth profile endpoint requires authentication
    When the user calls the /api/v1/auth/me endpoint without a token
    Then the response status is 401

  @AGM-103 @auth @api @smoke
  Scenario Outline: Role can fetch auth profile
    Given a <role> user with valid credentials
    When the user logs in with expected role <role>
    Then the login response contains access token
    When the user calls the /api/v1/auth/me endpoint
    Then the response status is 200

    Examples:
      | role    |
      | patient |
      | doctor  |
