from unittest.mock import patch

from app.models.ticket import Ticket


def test_create_ticket(
    client,
    created_customer,
    admin_headers,
    db_session
):
    customer_id = created_customer["id"]

    ticket_data = {
        "customer_id": customer_id,
        "subject": "Unable to log in",
        "description": "I cannot access my account.",
        "priority": "medium"
    }

    with patch(
        "app.api.tickets.BackgroundTasks.add_task"
    ) as mock_worker:

        response = client.post(
            "/api/v1/tickets",
            json=ticket_data,
            headers=admin_headers
        )

    assert response.status_code == 201, response.text

    data = response.json()

    assert data["customer_id"] == customer_id
    assert data["subject"] == ticket_data["subject"]
    assert data["description"] == ticket_data["description"]
    assert data["status"] == "open"
    assert data["id"] > 0

    mock_worker.assert_called_once()

    ticket = db_session.get(Ticket, data["id"])

    assert ticket is not None
    assert ticket.customer_id == customer_id
    assert ticket.subject == ticket_data["subject"]


def test_get_ticket_by_id(
    client,
    created_ticket,
    admin_headers
):
    ticket_id = created_ticket["id"]

    response = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers=admin_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["id"] == ticket_id
    assert data["subject"] == created_ticket["subject"]
    assert data["customer_id"] == created_ticket["customer_id"]


def test_get_nonexistent_ticket(
    client,
    admin_headers
):
    response = client.get(
        "/api/v1/tickets/999999999",
        headers=admin_headers
    )

    assert response.status_code == 404, response.text


def test_update_ticket_status(
    client,
    created_ticket,
    admin_headers,
    db_session
):
    ticket_id = created_ticket["id"]

    response = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        json={"status": "in_progress"},
        headers=admin_headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "in_progress"

    db_session.expire_all()

    ticket = db_session.get(Ticket, ticket_id)

    assert ticket is not None
    assert ticket.status == "in_progress"


def test_update_ticket_priority(
    client,
    created_ticket,
    admin_headers,
    db_session
):
    ticket_id = created_ticket["id"]

    response = client.patch(
        f"/api/v1/tickets/{ticket_id}/priority",
        json={"priority": "high"},
        headers=admin_headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["priority"] == "high"

    db_session.expire_all()

    ticket = db_session.get(Ticket, ticket_id)

    assert ticket is not None
    assert ticket.priority == "high"


def test_invalid_ticket_status(
    client,
    created_ticket,
    admin_headers
):
    ticket_id = created_ticket["id"]

    response = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        json={"status": "waiting_forever"},
        headers=admin_headers
    )

    assert response.status_code == 422, response.text

    get_response = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers=admin_headers
    )

    assert get_response.status_code == 200
    assert get_response.json()["status"] == "open"


def test_invalid_ticket_status_transition(
    client,
    created_ticket,
    admin_headers
):
    ticket_id = created_ticket["id"]

    valid_statuses = [
        "in_progress",
        "resolved",
        "closed"
    ]

    for ticket_status in valid_statuses:
        response = client.patch(
            f"/api/v1/tickets/{ticket_id}/status",
            json={"status": ticket_status},
            headers=admin_headers
        )

        assert response.status_code == 200, response.text
        assert response.json()["status"] == ticket_status

    invalid_response = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        json={"status": "in_progress"},
        headers=admin_headers
    )

    assert invalid_response.status_code in (400, 409)

    get_response = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers=admin_headers
    )

    assert get_response.status_code == 200
    assert get_response.json()["status"] == "closed"