Feature: Document report API regression
  Doctor report upload flow used by consultation records.

  @documents @api @regression
  Scenario: Doctor uploads and confirms a consultation report
    Given the patient and doctor API clients are authenticated
    When the patient books a consultation for the doctor workflow
    Then the workflow response status is 201
    When the doctor requests a report upload for the booked consultation
    Then the workflow response status is 200
    When the test uploads the report file to the presigned URL
    Then the presigned upload status is 200
    When the doctor confirms the report upload
    Then the workflow response status is 200
    When the doctor fetches the consultation reports
    Then the workflow response status is 200
    And the consultation reports include the uploaded report
