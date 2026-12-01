import uuid
from unittest.mock import patch

import pytest
from sqlalchemy import select, func

from app.core.security import hash_password, verify_password
from app.models.customer import Customer
from app.models.ticket import Ticket
from app.models.ticket_message import TicketMessage
from app.models.ai_automation_job import AIAutomationJob
from app.services.ticket_automation_service import (
    process_ai_automation_job
)


PORTAL_URL = "/api/v1/customer-portal"
AUTH_URL = "/api/v1/customer-auth"


@pytest.fixture
def another_customer(db_session):
    customer = Customer(
        name="Another Customer",
        email=f"customer-{uuid.uuid4().hex}@example.com",
        phone="0779876543",
        password_hash=hash_password("SecureCustomer123!"),
        is_active=True
    )

    db_session.add(customer)
    db_session.commit()
    db_session.refresh(customer)

    return customer


@pytest.fixture
def customer_portal_tickets(
    db_session,
    customer_user,
    another_customer
):
    tickets = {}

    ticket_data = [
        (
            "open",
            customer_user.id,
            "Login problem",
            "open",
            "medium"
        ),
        (
            "in_progress",
            customer_user.id,
            "Payment problem",
            "in_progress",
            "high"
        ),
        (
            "resolved",
            customer_user.id,
            "Account problem",
            "resolved",
            "low"
        ),
        (
            "closed",
            customer_user.id,
            "Previous problem",
            "closed",
            "medium"
        ),
        (
            "other",
            another_customer.id,
            "Private customer problem",
            "open",
            "urgent"
        )
    ]

    for key, customer_id, subject, status, priority in ticket_data:
        ticket = Ticket(
            customer_id=customer_id,
            subject=subject,
            description="This is a customer portal test ticket.",
            status=status,
            priority=priority
        )

        db_session.add(ticket)
        db_session.flush()

        tickets[key] = ticket.id

    db_session.commit()

    return tickets


def count_ticket_messages(db_session, ticket_id):
    return db_session.scalar(
        select(func.count(TicketMessage.id))
        .where(TicketMessage.ticket_id == ticket_id)
    )


def test_customer_dashboard_empty(
    client,
    customer_headers
):
    response = client.get(
        f"{PORTAL_URL}/dashboard",
        headers=customer_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["statistics"] == {
        "total": 0,
        "open": 0,
        "in_progress": 0,
        "resolved": 0,
        "closed": 0
    }

    assert data["recent_tickets"] == []


def test_customer_dashboard_statistics(
    client,
    customer_headers,
    customer_portal_tickets
):
    response = client.get(
        f"{PORTAL_URL}/dashboard",
        headers=customer_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["statistics"] == {
        "total": 4,
        "open": 1,
        "in_progress": 1,
        "resolved": 1,
        "closed": 1
    }

    recent_ticket_ids = {
        ticket["id"]
        for ticket in data["recent_tickets"]
    }

    expected_ids = {
        customer_portal_tickets["open"],
        customer_portal_tickets["in_progress"],
        customer_portal_tickets["resolved"],
        customer_portal_tickets["closed"]
    }

    assert recent_ticket_ids == expected_ids

    assert customer_portal_tickets["other"] not in (
        recent_ticket_ids
    )


def test_customer_can_create_ticket(
    client,
    customer_user,
    customer_headers,
    db_session
):
    payload = {
        "subject": "Unable to access account",
        "description": "I cannot access my account after login."
    }

    with patch(
        "app.api.customer_portal.BackgroundTasks.add_task"
    ) as mock_add_task:

        response = client.post(
            f"{PORTAL_URL}/tickets",
            json=payload,
            headers=customer_headers
        )

    assert response.status_code == 201, response.text

    data = response.json()

    assert data["subject"] == payload["subject"]
    assert data["description"] == payload["description"]
    assert data["status"] == "open"

    ticket = db_session.get(
        Ticket,
        data["id"]
    )

    assert ticket is not None
    assert ticket.customer_id == customer_user.id

    job = db_session.scalars(
        select(AIAutomationJob)
        .where(AIAutomationJob.ticket_id == ticket.id)
    ).one()

    assert job.status == "pending"
    assert job.attempt_count == 0

    mock_add_task.assert_called_once_with(
        process_ai_automation_job,
        job.id
    )


def test_customer_ticket_validation(
    client,
    customer_headers
):
    response = client.post(
        f"{PORTAL_URL}/tickets",
        json={
            "subject": "",
            "description": "Short"
        },
        headers=customer_headers
    )

    assert response.status_code == 422


def test_customer_cannot_create_ticket_for_another_customer(
    client,
    customer_headers,
    another_customer
):
    response = client.post(
        f"{PORTAL_URL}/tickets",
        json={
            "customer_id": another_customer.id,
            "subject": "Unauthorized ticket",
            "description": "Attempt to create a ticket for another customer."
        },
        headers=customer_headers
    )

    assert response.status_code == 422


def test_customer_ticket_list_is_scoped(
    client,
    customer_headers,
    customer_portal_tickets
):
    response = client.get(
        f"{PORTAL_URL}/tickets",
        headers=customer_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    ticket_ids = {
        ticket["id"]
        for ticket in data["items"]
    }

    assert data["total"] == 4

    assert ticket_ids == {
        customer_portal_tickets["open"],
        customer_portal_tickets["in_progress"],
        customer_portal_tickets["resolved"],
        customer_portal_tickets["closed"]
    }


def test_customer_ticket_pagination(
    client,
    customer_headers,
    customer_portal_tickets
):
    first_response = client.get(
        f"{PORTAL_URL}/tickets",
        params={
            "page": 1,
            "limit": 2
        },
        headers=customer_headers
    )

    second_response = client.get(
        f"{PORTAL_URL}/tickets",
        params={
            "page": 2,
            "limit": 2
        },
        headers=customer_headers
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_page = first_response.json()
    second_page = second_response.json()

    assert first_page["total"] == 4
    assert second_page["total"] == 4

    assert first_page["total_pages"] == 2
    assert second_page["total_pages"] == 2

    assert len(first_page["items"]) == 2
    assert len(second_page["items"]) == 2

    assert first_page["has_next"] is True
    assert first_page["has_previous"] is False

    assert second_page["has_next"] is False
    assert second_page["has_previous"] is True

    first_ids = {
        ticket["id"]
        for ticket in first_page["items"]
    }

    second_ids = {
        ticket["id"]
        for ticket in second_page["items"]
    }

    assert first_ids.isdisjoint(second_ids)

    assert first_ids | second_ids == {
        customer_portal_tickets["open"],
        customer_portal_tickets["in_progress"],
        customer_portal_tickets["resolved"],
        customer_portal_tickets["closed"]
    }


@pytest.mark.parametrize(
    "params, expected_ticket",
    [
        ({"status": "open"}, "open"),
        ({"priority": "high"}, "in_progress"),
        ({"search": "Payment"}, "in_progress")
    ]
)
def test_customer_ticket_filters(
    client,
    customer_headers,
    customer_portal_tickets,
    params,
    expected_ticket
):
    response = client.get(
        f"{PORTAL_URL}/tickets",
        params=params,
        headers=customer_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["total"] == 1
    assert len(data["items"]) == 1

    assert data["items"][0]["id"] == (
        customer_portal_tickets[expected_ticket]
    )


def test_customer_can_view_own_ticket(
    client,
    customer_headers,
    customer_portal_tickets
):
    ticket_id = customer_portal_tickets["open"]

    response = client.get(
        f"{PORTAL_URL}/tickets/{ticket_id}",
        headers=customer_headers
    )

    assert response.status_code == 200
    assert response.json()["id"] == ticket_id


def test_customer_cannot_view_another_customers_ticket(
    client,
    customer_headers,
    customer_portal_tickets
):
    ticket_id = customer_portal_tickets["other"]

    response = client.get(
        f"{PORTAL_URL}/tickets/{ticket_id}",
        headers=customer_headers
    )

    assert response.status_code == 404


def test_customer_can_read_ticket_messages(
    client,
    customer_headers,
    customer_portal_tickets,
    db_session
):
    ticket_id = customer_portal_tickets["open"]
    other_ticket_id = customer_portal_tickets["other"]

    messages = [
        TicketMessage(
            ticket_id=ticket_id,
            sender_type="customer",
            content="I need help with my account."
        ),
        TicketMessage(
            ticket_id=ticket_id,
            sender_type="agent",
            content="We are investigating your issue."
        ),
        TicketMessage(
            ticket_id=ticket_id,
            sender_type="ai",
            content="Internal AI generated message."
        ),
        TicketMessage(
            ticket_id=other_ticket_id,
            sender_type="agent",
            content="Another customer's private message."
        )
    ]

    db_session.add_all(messages)
    db_session.flush()

    expected_ids = [
        messages[0].id,
        messages[1].id
    ]

    db_session.commit()

    response = client.get(
        f"{PORTAL_URL}/tickets/{ticket_id}/messages",
        headers=customer_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert len(data) == 2

    assert [
        message["id"]
        for message in data
    ] == expected_ids

    assert [
        message["sender_type"]
        for message in data
    ] == ["customer", "agent"]


def test_customer_can_send_message(
    client,
    customer_headers,
    customer_portal_tickets,
    db_session
):
    ticket_id = customer_portal_tickets["open"]

    response = client.post(
        f"{PORTAL_URL}/tickets/{ticket_id}/messages",
        json={
            "content": "Thank you. I still need assistance."
        },
        headers=customer_headers
    )

    assert response.status_code == 201, response.text

    data = response.json()

    assert data["ticket_id"] == ticket_id
    assert data["sender_type"] == "customer"

    message = db_session.get(
        TicketMessage,
        data["id"]
    )

    assert message is not None
    assert message.sender_type == "customer"

    assert message.content == (
        "Thank you. I still need assistance."
    )


def test_customer_cannot_read_another_ticket_messages(
    client,
    customer_headers,
    customer_portal_tickets
):
    ticket_id = customer_portal_tickets["other"]

    response = client.get(
        f"{PORTAL_URL}/tickets/{ticket_id}/messages",
        headers=customer_headers
    )

    assert response.status_code == 404


def test_customer_cannot_send_message_to_another_ticket(
    client,
    customer_headers,
    customer_portal_tickets,
    db_session
):
    ticket_id = customer_portal_tickets["other"]

    before = count_ticket_messages(
        db_session,
        ticket_id
    )

    response = client.post(
        f"{PORTAL_URL}/tickets/{ticket_id}/messages",
        json={
            "content": "Unauthorized message."
        },
        headers=customer_headers
    )

    assert response.status_code == 404

    after = count_ticket_messages(
        db_session,
        ticket_id
    )

    assert after == before


def test_customer_cannot_message_closed_ticket(
    client,
    customer_headers,
    customer_portal_tickets,
    db_session
):
    ticket_id = customer_portal_tickets["closed"]

    before = count_ticket_messages(
        db_session,
        ticket_id
    )

    response = client.post(
        f"{PORTAL_URL}/tickets/{ticket_id}/messages",
        json={
            "content": "Please respond to this message."
        },
        headers=customer_headers
    )

    assert response.status_code == 409

    after = count_ticket_messages(
        db_session,
        ticket_id
    )

    assert after == before


def test_customer_cannot_impersonate_agent(
    client,
    customer_headers,
    customer_portal_tickets
):
    ticket_id = customer_portal_tickets["open"]

    response = client.post(
        f"{PORTAL_URL}/tickets/{ticket_id}/messages",
        json={
            "content": "Fake agent response.",
            "sender_type": "agent"
        },
        headers=customer_headers
    )

    assert response.status_code == 422


def test_customer_cannot_send_empty_message(
    client,
    customer_headers,
    customer_portal_tickets
):
    ticket_id = customer_portal_tickets["open"]

    response = client.post(
        f"{PORTAL_URL}/tickets/{ticket_id}/messages",
        json={
            "content": "   "
        },
        headers=customer_headers
    )

    assert response.status_code == 422


def test_customer_can_update_profile(
    client,
    customer_user,
    customer_headers,
    db_session
):
    customer_id = customer_user.id

    response = client.patch(
        f"{AUTH_URL}/me",
        json={
            "name": "Updated Customer",
            "email": customer_user.email,
            "phone": "0712345678"
        },
        headers=customer_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["name"] == "Updated Customer"
    assert data["phone"] == "0712345678"

    db_session.expire_all()

    customer = db_session.get(
        Customer,
        customer_id
    )

    assert customer.name == "Updated Customer"
    assert customer.phone == "0712345678"


def test_customer_cannot_change_email_without_password(
    client,
    customer_user,
    customer_headers,
    db_session
):
    customer_id = customer_user.id
    original_email = customer_user.email

    response = client.patch(
        f"{AUTH_URL}/me",
        json={
            "name": customer_user.name,
            "email": f"updated-{uuid.uuid4().hex}@example.com",
            "phone": customer_user.phone
        },
        headers=customer_headers
    )

    assert response.status_code == 400

    db_session.expire_all()

    customer = db_session.get(
        Customer,
        customer_id
    )

    assert customer.email == original_email


def test_customer_can_change_password(
    client,
    customer_user,
    customer_headers,
    customer_password,
    db_session
):
    customer_id = customer_user.id
    customer_email = customer_user.email
    new_password = "NewSecureCustomer456!"

    response = client.patch(
        f"{AUTH_URL}/change-password",
        json={
            "current_password": customer_password,
            "new_password": new_password
        },
        headers=customer_headers
    )

    assert response.status_code == 200, response.text

    db_session.expire_all()

    customer = db_session.get(
        Customer,
        customer_id
    )

    assert verify_password(
        new_password,
        customer.password_hash
    )

    assert not verify_password(
        customer_password,
        customer.password_hash
    )

    old_login = client.post(
        f"{AUTH_URL}/login",
        json={
            "email": customer_email,
            "password": customer_password
        }
    )

    new_login = client.post(
        f"{AUTH_URL}/login",
        json={
            "email": customer_email,
            "password": new_password
        }
    )

    assert old_login.status_code == 401
    assert new_login.status_code == 200


def test_customer_cannot_change_password_with_wrong_password(
    client,
    customer_user,
    customer_headers,
    customer_password,
    db_session
):
    customer_id = customer_user.id
    original_hash = customer_user.password_hash

    response = client.patch(
        f"{AUTH_URL}/change-password",
        json={
            "current_password": "IncorrectPassword123!",
            "new_password": "NewSecureCustomer456!"
        },
        headers=customer_headers
    )

    assert response.status_code == 400

    db_session.expire_all()

    customer = db_session.get(
        Customer,
        customer_id
    )

    assert customer.password_hash == original_hash

    assert verify_password(
        customer_password,
        customer.password_hash
    )