Feature: Patient consultation booking API
  In-clinic booking validations for patient consultation slots.

  @AGM-202 @booking @api @regression
  Scenario: Patient books a valid in-clinic slot
    Given the patient API client is authenticated
    When the patient books a consultation for a future date in the MORNING session
    Then the booking response status is 201
    And the booking consultation status is "WAITING_FOR_CONSULTATION"
    And the booking is persisted in the database

  @AGM-202 @booking @api @regression
  Scenario: Booking fails without reason
    Given the patient API client is authenticated
    When the patient attempts to book with an empty reason for a future date in the AFTERNOON session
    Then the booking response status is 422

  @AGM-202 @booking @api @regression
  Scenario: Booking fails when only scheduled date is provided
    Given the patient API client is authenticated
    When the patient attempts to book with a scheduled date but no session
    Then the booking response status is 400
    And the booking error detail is "Both scheduled_date and session are required for slot booking"

  @AGM-202 @booking @api @regression
  Scenario: Booking fails for a past date
    Given the patient API client is authenticated
    When the patient attempts to book for a past date in the MORNING session
    Then the booking response status is 400
    And the booking error detail is "Cannot book a consultation for a past date"

  @AGM-202 @booking @api @regression
  Scenario: Patient cannot book the same slot twice
    Given the patient API client is authenticated
    When the patient books a consultation for a future date in the AFTERNOON session
    And the patient attempts to book the same date and session again
    Then the duplicate booking response status is 409
    And the duplicate booking error detail contains already booked
