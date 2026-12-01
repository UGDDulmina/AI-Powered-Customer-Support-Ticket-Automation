def test_admin_authentication_fixture(client, admin_user, admin_headers):
    response = client.get(
        "/api/v1/auth/me",
        headers=admin_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["id"] == admin_user.id
    assert data["role"] == "admin"
    assert data["is_active"] is True


def test_agent_authentication_fixture(client, agent_user, agent_headers):
    response = client.get(
        "/api/v1/auth/me",
        headers=agent_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["id"] == agent_user.id
    assert data["role"] == "agent"
    assert data["is_active"] is True


def test_authenticated_customer_fixture(created_customer):
    assert created_customer["id"] > 0
    assert created_customer["email"] == "john.smith@example.com"


def test_authenticated_ticket_fixture(created_ticket, created_customer):
    assert created_ticket["id"] > 0
    assert created_ticket["customer_id"] == created_customer["id"]
    assert created_ticket["status"] == "open"


def test_authenticated_support_agent_fixture(create_support_agent):
    assert create_support_agent["id"] > 0
    assert create_support_agent["role"] == "agent"
    assert "password_hash" not in create_support_agent