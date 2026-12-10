Feature: Clinical AI Assistant chat
  As a doctor
  I want to ask the AI assistant clinical questions
  So that I get grounded answers from clinic records and documents

  @smoke @ui @regression
  Scenario: AI assistant answers a patient count question
    Given I am logged in as a doctor
    When I open the AI chat
    And I ask "How many patients do I have?"
    Then I should receive an AI response
    And the response should not be empty
    And the response should cite its sources

  @ui @regression
  Scenario: AI chat minimizes and restores without losing history
    Given I am logged in as a doctor
    When I open the AI chat
    And I ask "How many patients do I have?"
    And I minimize the chat
    Then the chat should be minimized
    When I restore the chat
    Then my previous conversation should still be visible

  @ui @regression
  Scenario: AI assistant scopes follow-up questions to the patient
    Given I am logged in as a doctor
    When I open the AI chat
    And I ask "Tell me about patient AYU-000001"
    And I ask "What prescriptions were given for him?"
    Then the follow-up response should only reference that patient
