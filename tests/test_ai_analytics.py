from datetime import datetime, timezone

from app.models.ai_reply_suggestion import AIReplySuggestion


def test_ai_suggestion_statistics(
    client,
    created_ticket,
    admin_headers,
    agent_user,
    db_session
):
    ticket_id = created_ticket["id"]

    initial_response = client.get(
        "/api/v1/ai-analytics/replies",
        headers=admin_headers
    )

    assert initial_response.status_code == 200

    initial_data = initial_response.json()

    statuses = [
        "pending",
        "pending",
        "pending",
        "approved",
        "approved",
        "rejected",
        "sent",
        "sent",
        "sent",
        "sent"
    ]

    for index, suggestion_status in enumerate(statuses):
        suggestion = AIReplySuggestion(
            ticket_id=ticket_id,
            suggested_reply=f"Test AI reply number {index + 1}",
            status=suggestion_status,
            edited_reply=(
                "This is an improved support reply."
                if index == 3
                else None
            ),
            reviewed_by_agent_id=(
                agent_user.id
                if suggestion_status != "pending"
                else None
            ),
            reviewed_at=(
                datetime.now(timezone.utc)
                if suggestion_status != "pending"
                else None
            )
        )

        db_session.add(suggestion)

    db_session.flush()

    response = client.get(
        "/api/v1/ai-analytics/replies",
        headers=admin_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["total_suggestions"] == (
        initial_data["total_suggestions"] + 10
    )

    assert data["pending_suggestions"] == (
        initial_data["pending_suggestions"] + 3
    )

    assert data["approved_suggestions"] == (
        initial_data["approved_suggestions"] + 2
    )

    assert data["rejected_suggestions"] == (
        initial_data["rejected_suggestions"] + 1
    )

    assert data["sent_suggestions"] == (
        initial_data["sent_suggestions"] + 4
    )

    assert data["edited_suggestions"] == (
        initial_data["edited_suggestions"] + 1
    )

    accepted_suggestions = (
        data["approved_suggestions"]
        + data["sent_suggestions"]
    )

    reviewed_suggestions = (
        accepted_suggestions
        + data["rejected_suggestions"]
    )

    expected_approval_rate = round(
        accepted_suggestions / reviewed_suggestions * 100,
        2
    )

    expected_rejection_rate = round(
        data["rejected_suggestions"]
        / reviewed_suggestions * 100,
        2
    )

    expected_send_rate = round(
        data["sent_suggestions"]
        / data["total_suggestions"] * 100,
        2
    )

    assert data["approval_rate"] == expected_approval_rate
    assert data["rejection_rate"] == expected_rejection_rate
    assert data["send_rate"] == expected_send_rate

    assert data["total_suggestions"] == (
        data["pending_suggestions"]
        + data["approved_suggestions"]
        + data["rejected_suggestions"]
        + data["sent_suggestions"]
    )


def test_ai_analytics_requires_authentication(client):
    response = client.get(
        "/api/v1/ai-analytics/replies"
    )

    assert response.status_code == 401


def test_agent_cannot_access_ai_analytics(
    client,
    agent_headers
):
    response = client.get(
        "/api/v1/ai-analytics/replies",
        headers=agent_headers
    )

    assert response.status_code == 403