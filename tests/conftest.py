import os
from unittest.mock import patch
import uuid
import pytest

from app.models.ticket import Ticket

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from fastapi.testclient import TestClient

from app.main import app
from app.db.dependencies import get_db

from app.models.ai_reply_suggestion import AIReplySuggestion

from sqlalchemy.engine import make_url

from app.schemas.support_agent import SupportAgentBase

from app.core.security import create_access_token, hash_password
from app.models.support_agent import SupportAgent

from app.models.customer import Customer
from app.core.customer_security import create_customer_access_token
from app.core.security import hash_password

load_dotenv()

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    raise RuntimeError("TEST_DATABASE_URL is not configured")

parsed_url = make_url(TEST_DATABASE_URL)

if parsed_url.database != "ai_support_test_db":
    raise RuntimeError("Refusing to test against a non-test database")

test_engine = create_engine(TEST_DATABASE_URL)

TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine
    )


def override_get_db():

    database_session = TestingSessionLocal()

    try:
        yield database_session
    finally:
        database_session.close()



@pytest.fixture
def db_session():

    connection = test_engine.connect()
    transaction = connection.begin()

    session = TestingSessionLocal(
        bind=connection,
        join_transaction_mode="create_savepoint"
    )

    try:
        yield session

    finally:
        session.close()
        transaction.rollback()
        connection.close()

    

@pytest.fixture
def client(db_session):

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)

@pytest.fixture
def sample_customer():
    return{
    "name": "John Smith",
    "email": "john.smith@example.com",
    "phone": "0771234567"
}

@pytest.fixture
def created_customer(client, sample_customer, admin_headers):
    response = client.post(
        "/api/v1/customers",
        json=sample_customer,
        headers=admin_headers
    )

    assert response.status_code == 201, response.text

    return response.json()

@pytest.fixture
def created_ticket(client, created_customer, admin_headers):
    ticket_data = {
        "customer_id": created_customer["id"],
        "subject": "Unable to log in",
        "description": "I cannot access my account.",
        "priority": "medium"
    }

    with patch("app.api.tickets.BackgroundTasks.add_task") as mock_worker:
        response = client.post(
            "/api/v1/tickets",
            json=ticket_data,
            headers=admin_headers
        )

    assert response.status_code == 201, response.text

    mock_worker.assert_called_once()

    return response.json()



@pytest.fixture
def created_ai_suggestion(db_session, created_ticket):

    suggestion = AIReplySuggestion(
        ticket_id=created_ticket["id"],
        suggested_reply=(
            "Thank you for contacting support. "
            "Please try resetting your password."
        ),
        status="pending"
    )

    db_session.add(suggestion)
    db_session.flush()

    return suggestion

@pytest.fixture
def sample_agent():
    return{
    "name": "John Smith",
    "email": f"agent-{uuid.uuid4().hex}@example.com"
}

@pytest.fixture
def create_support_agent(client, sample_agent, admin_headers):
    response = client.post(
        "/api/v1/agents/register",
        json={
            **sample_agent,
            "password": "SecurePassword123!",
            "role": "agent"
        },
        headers=admin_headers
    )

    assert response.status_code == 201, response.text

    return response.json()

@pytest.fixture
def admin_user(db_session):
    admin = SupportAgent(
        name="Test Administrator",
        email=f"admin-{uuid.uuid4().hex}@example.com",
        password_hash=hash_password("SecurePassword123!"),
        role="admin",
        is_active=True
    )

    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)

    return admin

@pytest.fixture
def agent_user(db_session):
    agent = SupportAgent(
        name="Test Support Agent",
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
def admin_headers(admin_user):
    token = create_access_token(admin_user.id)

    return {
        "Authorization": f"Bearer {token}"
    }


@pytest.fixture
def agent_headers(agent_user):
    token = create_access_token(agent_user.id)

    return {
        "Authorization": f"Bearer {token}"
    }

@pytest.fixture
def assigned_ticket(
    db_session,
    created_ticket,
    agent_user
):
    ticket = db_session.get(
        Ticket,
        created_ticket["id"]
    )

    assert ticket is not None

    ticket.assigned_agent_id = agent_user.id

    db_session.commit()
    db_session.refresh(ticket)

    return ticket

@pytest.fixture
def customer_password():
    return "SecureCustomer123!"


@pytest.fixture
def customer_registration_data(customer_password):
    return {
        "name": "Test Customer",
        "email": f"customer-{uuid.uuid4().hex}@example.com",
        "phone": "0771234567",
        "password": customer_password
    }


@pytest.fixture
def customer_user(
    db_session,
    customer_registration_data
):
    customer = Customer(
        name=customer_registration_data["name"],
        email=customer_registration_data["email"],
        phone=customer_registration_data["phone"],
        password_hash=hash_password(
            customer_registration_data["password"]
        ),
        is_active=True
    )

    db_session.add(customer)
    db_session.commit()
    db_session.refresh(customer)

    return customer


@pytest.fixture
def customer_headers(customer_user):
    token = create_customer_access_token(
        customer_user.id
    )

    return {
        "Authorization": f"Bearer {token}"
    }

