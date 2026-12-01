from unittest.mock import patch

from app.models.ai_reply_suggestion import AIReplySuggestion


def test_generate_ai_suggestion(
    client,
    assigned_ticket,
    agent_headers,
    db_session
):
    ticket_id = assigned_ticket.id

    fake_reply = (
        "Thank you for contacting support. "
        "Please try resetting your password."
    )

    with patch(
        "app.api.tickets.generate_ticket_reply",
        return_value=fake_reply
    ) as mock_generate:

        response = client.post(
            f"/api/v1/tickets/{ticket_id}/suggest-reply",
            headers=agent_headers
        )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["ticket_id"] == ticket_id
    assert data["status"] == "pending"
    assert data["suggested_reply"] == fake_reply

    mock_generate.assert_called_once()

    suggestion = db_session.get(
        AIReplySuggestion,
        data["id"]
    )

    assert suggestion is not None
    assert suggestion.ticket_id == ticket_id
    assert suggestion.status == "pending"
    assert suggestion.suggested_reply == fake_reply