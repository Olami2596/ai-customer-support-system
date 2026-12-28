from app.services.classification_service import ClassificationService

service = ClassificationService()

message = (
    "I was charged twice for my subscription this month, "
    "and I cannot access my dashboard."
)

result = service.classify(message)

print("\nMULTI-INTENT CLASSIFICATION RESULT")
print("=" * 50)

print("Primary intent:", result.intent.value)
print("Provider:", result.provider)
print("Model:", result.model)

for index, issue in enumerate(result.issues, start=1):
    print(f"\nIssue {index}")
    print("Intent:", issue.intent.value)
    print("Description:", issue.issue_description)
    print("Search query:", issue.search_query)

assert len(result.issues) >= 2, "Expected Gemini to identify at least two issues."

intents = {issue.intent for issue in result.issues}

assert "refund_request" in {intent.value for intent in intents}

assert "technical_issue" in {intent.value for intent in intents}

print("\nMulti-intent classification: SUCCESS")
