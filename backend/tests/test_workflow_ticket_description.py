from types import SimpleNamespace

from app.workflow_service import _build_escalation_ticket_description


def test_escalation_description_keeps_key_context_and_limits_repeated_details():
    run = SimpleNamespace(
        id="workflow-123",
        issue="Unable to connect to the Internet from the library.",
    )
    diagnosis = {
        "summary": "Unable to connect to the Internet.",
        "likely_causes": [f"Possible cause {index}" for index in range(1, 7)],
        "troubleshooting_steps": [f"Suggested step {index}" for index in range(1, 8)],
    }

    description = _build_escalation_ticket_description(run, diagnosis)

    assert "Reported issue: Unable to connect to the Internet from the library." in description
    assert "AI summary: Unable to connect to the Internet." in description
    assert "Possible cause 3" in description
    assert "Possible cause 4" not in description
    assert "Suggested step 3" in description
    assert "Suggested step 4" not in description
    assert "Workflow check was simulated" in description
    assert "Workflow reference: workflow-123" in description
    assert len(description) < 1200


def test_long_issue_and_suggestions_are_clipped_in_ticket_description():
    run = SimpleNamespace(id="workflow-long", issue="x" * 2000)
    diagnosis = {"summary": "y" * 500, "likely_causes": ["z" * 500], "troubleshooting_steps": ["w" * 500]}

    description = _build_escalation_ticket_description(run, diagnosis)

    assert len(description) < 1200
    assert description.endswith("Workflow reference: workflow-long")
