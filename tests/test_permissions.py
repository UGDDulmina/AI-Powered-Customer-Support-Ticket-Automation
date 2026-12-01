import uuid

import pytest

from app.core.security import hash_password
from app.models.support_agent import SupportAgent
from app.models.ticket import Ticket


@pytest.fixture
def another_agent(db_session):
    agent = SupportAgent(
        name="Another Support Agent",
        email=f"agent-{uuid.uuid4().hex}@example.com",
        password_hash=hash_password("SecurePassword123!"),
        role="agent",
        is_active=True
    )

    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)

    return agent


@pytest.fixture
def ownership_tickets(
    db_session,
    created_customer,
    agent_user,
    another_agent
):
    tickets = {}

    assignments = {
        "own": agent_user.id,
        "other": another_agent.id,
        "unassigned": None
    }

    for key, agent_id in assignments.items():
        ticket = Ticket(
            customer_id=created_customer["id"],
            subject=f"Test ticket {key}",
            description="This ticket is used for ownership testing.",
            status="open",
            priority="medium",
            assigned_agent_id=agent_id
        )

        db_session.add(ticket)
        db_session.flush()

        tickets[key] = ticket.id

    db_session.commit()

    return tickets


def test_admin_can_access_all_tickets(
    client,
    ownership_tickets,
    admin_headers
):
    for ticket_id in ownership_tickets.values():
        response = client.get(
            f"/api/v1/tickets/{ticket_id}",
            headers=admin_headers
        )

        assert response.status_code == 200, response.text
        assert response.json()["id"] == ticket_id


def test_agent_can_access_assigned_ticket(
    client,
    ownership_tickets,
    agent_headers
):
    ticket_id = ownership_tickets["own"]

    response = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers=agent_headers
    )

    assert response.status_code == 200
    assert response.json()["id"] == ticket_id


def test_agent_cannot_access_another_agents_ticket(
    client,
    ownership_tickets,
    agent_headers
):
    ticket_id = ownership_tickets["other"]

    response = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers=agent_headers
    )

    assert response.status_code == 403


def test_agent_cannot_access_unassigned_ticket(
    client,
    ownership_tickets,
    agent_headers
):
    ticket_id = ownership_tickets["unassigned"]

    response = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers=agent_headers
    )

    assert response.status_code == 403


def test_agent_ticket_list_is_scoped(
    client,
    ownership_tickets,
    agent_user,
    agent_headers
):
    response = client.get(
        "/api/v1/tickets",
        headers=agent_headers
    )

    assert response.status_code == 200, response.text

    items = response.json()["items"]

    ticket_ids = {
        ticket["id"]
        for ticket in items
    }

    assert ownership_tickets["own"] in ticket_ids
    assert ownership_tickets["other"] not in ticket_ids
    assert ownership_tickets["unassigned"] not in ticket_ids

    assert all(
        ticket["assigned_agent_id"] == agent_user.id
        for ticket in items
    )


def test_agent_cannot_filter_another_agents_tickets(
    client,
    another_agent,
    agent_headers
):
    response = client.get(
        "/api/v1/tickets",
        params={
            "assigned_agent_id": another_agent.id
        },
        headers=agent_headers
    )

    assert response.status_code == 403


def test_agent_can_update_assigned_ticket_status(
    client,
    ownership_tickets,
    agent_headers
):
    ticket_id = ownership_tickets["own"]

    response = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        json={
            "status": "in_progress"
        },
        headers=agent_headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "in_progress"


def test_agent_cannot_update_another_agents_ticket(
    client,
    ownership_tickets,
    agent_headers,
    db_session
):
    ticket_id = ownership_tickets["other"]

    response = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        json={
            "status": "in_progress"
        },
        headers=agent_headers
    )

    assert response.status_code == 403

    db_session.expire_all()

    ticket = db_session.get(Ticket, ticket_id)

    assert ticket.status == "open"


def test_agent_cannot_update_ticket_priority(
    client,
    ownership_tickets,
    agent_headers,
    db_session
):
    ticket_id = ownership_tickets["own"]

    response = client.patch(
        f"/api/v1/tickets/{ticket_id}/priority",
        json={
            "priority": "urgent"
        },
        headers=agent_headers
    )

    assert response.status_code == 403

    db_session.expire_all()

    ticket = db_session.get(Ticket, ticket_id)

    assert ticket.priority == "medium"


def test_agent_cannot_manage_customers(
    client,
    agent_headers
):
    response = client.get(
        "/api/v1/customers",
        headers=agent_headers
    )

    assert response.status_code == 403


def test_agent_cannot_create_ticket(
    client,
    created_customer,
    agent_headers
):
    response = client.post(
        "/api/v1/tickets",
        json={
            "customer_id": created_customer["id"],
            "subject": "Unauthorized ticket creation",
            "description": "This operation should not be permitted.",
            "priority": "medium"
        },
        headers=agent_headers
    )

    assert response.status_code == 403


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/v1/auth/me",
        "/api/v1/customers",
        "/api/v1/tickets",
        "/api/v1/ai-analytics/replies"
    ]
)
def test_customer_cannot_access_staff_endpoints(
    client,
    customer_headers,
    endpoint
):
    response = client.get(
        endpoint,
        headers=customer_headers
    )

    assert response.status_code == 401


def test_staff_cannot_access_customer_portal(
    client,
    admin_headers,
    agent_headers
):
    for headers in (admin_headers, agent_headers):
        response = client.get(
            "/api/v1/customer-portal/dashboard",
            headers=headers
        )

        assert response.status_code == 401


def test_agent_cannot_read_another_ticket_messages(
    client,
    ownership_tickets,
    agent_headers
):
    ticket_id = ownership_tickets["other"]

    response = client.get(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers=agent_headers
    )

    assert response.status_code == 403


def test_agent_cannot_generate_ai_for_another_ticket(
    client,
    ownership_tickets,
    agent_headers
):
    ticket_id = ownership_tickets["other"]

    response = client.post(
        f"/api/v1/tickets/{ticket_id}/suggest-reply",
        headers=agent_headers
    )

    assert response.status_code == 403