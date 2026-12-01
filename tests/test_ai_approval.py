from sqlalchemy import select, func

from app.models.ticket_message import TicketMessage
from app.models.ai_reply_suggestion import AIReplySuggestion


def test_approve_ai_suggestion(
    client,
    created_ai_suggestion,
    assigned_ticket,
    agent_user,
    agent_headers,
    db_session
):
    suggestion_id = created_ai_suggestion.id

    response = client.patch(
        f"/api/v1/tickets/{suggestion_id}/review",
        json={
            "action": "approve",
            "agent_id": agent_user.id,
            "edited_reply": None
        },
        headers=agent_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["id"] == suggestion_id
    assert data["status"] == "approved"
    assert data["reviewed_by_agent_id"] == agent_user.id
    assert data["reviewed_at"] is not None

    db_session.refresh(created_ai_suggestion)

    assert created_ai_suggestion.status == "approved"


def test_reject_ai_suggestion(
    client,
    created_ai_suggestion,
    assigned_ticket,
    agent_user,
    agent_headers,
    db_session
):
    suggestion_id = created_ai_suggestion.id

    response = client.patch(
        f"/api/v1/tickets/{suggestion_id}/review",
        json={
            "action": "reject",
            "agent_id": agent_user.id,
            "edited_reply": None
        },
        headers=agent_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["id"] == suggestion_id
    assert data["status"] == "rejected"
    assert data["reviewed_by_agent_id"] == agent_user.id
    assert data["edited_reply"] is None
    assert data["reviewed_at"] is not None

    db_session.refresh(created_ai_suggestion)

    assert created_ai_suggestion.status == "rejected"


def test_reject_ai_suggestion_with_edited_reply(
    client,
    created_ai_suggestion,
    assigned_ticket,
    agent_user,
    agent_headers,
    db_session
):
    suggestion_id = created_ai_suggestion.id

    response = client.patch(
        f"/api/v1/tickets/{suggestion_id}/review",
        json={
            "action": "reject",
            "agent_id": agent_user.id,
            "edited_reply": "This is an edited reply"
        },
        headers=agent_headers
    )

    assert response.status_code == 422, response.text

    db_session.refresh(created_ai_suggestion)

    assert created_ai_suggestion.status == "pending"
    assert created_ai_suggestion.edited_reply is None
    assert created_ai_suggestion.reviewed_by_agent_id is None
    assert created_ai_suggestion.reviewed_at is None


def test_cannot_review_approved_suggestion_again(
    client,
    created_ai_suggestion,
    assigned_ticket,
    agent_user,
    agent_headers
):
    suggestion_id = created_ai_suggestion.id

    first_response = client.patch(
        f"/api/v1/tickets/{suggestion_id}/review",
        json={
            "action": "approve",
            "agent_id": agent_user.id
        },
        headers=agent_headers
    )

    assert first_response.status_code == 200
    assert first_response.json()["status"] == "approved"

    second_response = client.patch(
        f"/api/v1/tickets/{suggestion_id}/review",
        json={
            "action": "reject",
            "agent_id": agent_user.id
        },
        headers=agent_headers
    )

    assert second_response.status_code == 409
    assert second_response.json()["detail"] == (
        "Suggestion has already been reviewed"
    )


def test_send_approved_ai_reply(
    client,
    created_ai_suggestion,
    assigned_ticket,
    agent_user,
    agent_headers,
    db_session
):
    suggestion_id = created_ai_suggestion.id
    ticket_id = created_ai_suggestion.ticket_id

    approve_response = client.patch(
        f"/api/v1/tickets/{suggestion_id}/review",
        json={
            "action": "approve",
            "agent_id": agent_user.id
        },
        headers=agent_headers
    )

    assert approve_response.status_code == 200
    assert approve_response.json()["status"] == "approved"

    send_response = client.post(
        f"/api/v1/ai-suggestions/{suggestion_id}/send",
        json={
            "agent_id": agent_user.id
        },
        headers=agent_headers
    )

    assert send_response.status_code == 200, send_response.text

    data = send_response.json()

    assert data["suggestion_id"] == suggestion_id
    assert data["ticket_id"] == ticket_id
    assert data["status"] == "sent"
    assert data["sender_type"] == "agent"
    assert data["message_id"] > 0

    db_session.expire_all()

    suggestion = db_session.get(
        AIReplySuggestion,
        suggestion_id
    )

    message = db_session.get(
        TicketMessage,
        data["message_id"]
    )

    assert suggestion is not None
    assert suggestion.status == "sent"

    assert message is not None
    assert message.ticket_id == ticket_id
    assert message.sender_type == "agent"
    assert message.content == suggestion.suggested_reply


def test_cannot_send_ai_reply_twice(
    client,
    created_ai_suggestion,
    assigned_ticket,
    agent_user,
    agent_headers,
    db_session
):
    suggestion_id = created_ai_suggestion.id
    ticket_id = created_ai_suggestion.ticket_id

    approve_response = client.patch(
        f"/api/v1/tickets/{suggestion_id}/review",
        json={
            "action": "approve",
            "agent_id": agent_user.id
        },
        headers=agent_headers
    )

    assert approve_response.status_code == 200

    first_response = client.post(
        f"/api/v1/ai-suggestions/{suggestion_id}/send",
        json={
            "agent_id": agent_user.id
        },
        headers=agent_headers
    )

    assert first_response.status_code == 200
    assert first_response.json()["status"] == "sent"

    message_id = first_response.json()["message_id"]

    db_session.expire_all()

    message_count_before = db_session.scalar(
        select(func.count(TicketMessage.id))
        .where(TicketMessage.ticket_id == ticket_id)
    )

    second_response = client.post(
        f"/api/v1/ai-suggestions/{suggestion_id}/send",
        json={
            "agent_id": agent_user.id
        },
        headers=agent_headers
    )

    assert second_response.status_code == 409

    db_session.expire_all()

    message_count_after = db_session.scalar(
        select(func.count(TicketMessage.id))
        .where(TicketMessage.ticket_id == ticket_id)
    )

    assert message_count_after == message_count_before

    message = db_session.get(
        TicketMessage,
        message_id
    )

    assert message is not None

    suggestion = db_session.get(
        AIReplySuggestion,
        suggestion_id
    )

    assert suggestion.status == "sent"