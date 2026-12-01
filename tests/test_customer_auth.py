from datetime import datetime, timedelta, timezone

import jwt

from app.models.customer import Customer
from app.core.security import verify_password
from app.core.customer_security import (
    get_customer_jwt_secret,
    decode_customer_access_token
)


def test_customer_registration(
    client,
    customer_registration_data,
    db_session
):
    response = client.post(
        "/api/v1/customer-auth/register",
        json=customer_registration_data
    )

    assert response.status_code == 201, response.text

    data = response.json()

    assert data["id"] > 0
    assert data["name"] == customer_registration_data["name"]
    assert data["email"] == customer_registration_data["email"]
    assert data["role"] == "customer"
    assert data["is_active"] is True

    assert "password" not in data
    assert "password_hash" not in data

    customer = db_session.get(
        Customer,
        data["id"]
    )

    assert customer is not None
    assert customer.password_hash is not None

    assert customer.password_hash != (
        customer_registration_data["password"]
    )

    assert verify_password(
        customer_registration_data["password"],
        customer.password_hash
    )


def test_duplicate_customer_registration(
    client,
    customer_registration_data
):
    first_response = client.post(
        "/api/v1/customer-auth/register",
        json=customer_registration_data
    )

    assert first_response.status_code == 201

    second_response = client.post(
        "/api/v1/customer-auth/register",
        json=customer_registration_data
    )

    assert second_response.status_code == 409


def test_customer_registration_invalid_email(
    client,
    customer_registration_data
):
    customer_registration_data["email"] = "invalid-email"

    response = client.post(
        "/api/v1/customer-auth/register",
        json=customer_registration_data
    )

    assert response.status_code == 422


def test_customer_registration_weak_password(
    client,
    customer_registration_data
):
    customer_registration_data["password"] = "123"

    response = client.post(
        "/api/v1/customer-auth/register",
        json=customer_registration_data
    )

    assert response.status_code == 422


def test_customer_login_success(
    client,
    customer_user,
    customer_password
):
    response = client.post(
        "/api/v1/customer-auth/login",
        json={
            "email": customer_user.email,
            "password": customer_password
        }
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str)

    customer_id = decode_customer_access_token(
        data["access_token"]
    )

    assert customer_id == customer_user.id

    profile_response = client.get(
        "/api/v1/customer-auth/me",
        headers={
            "Authorization": f"Bearer {data['access_token']}"
        }
    )

    assert profile_response.status_code == 200
    assert profile_response.json()["id"] == customer_user.id


def test_customer_login_invalid_password(
    client,
    customer_user
):
    response = client.post(
        "/api/v1/customer-auth/login",
        json={
            "email": customer_user.email,
            "password": "IncorrectPassword123!"
        }
    )

    assert response.status_code == 401
    assert "access_token" not in response.json()


def test_inactive_customer_cannot_login(
    client,
    customer_user,
    customer_password,
    db_session
):
    customer_user.is_active = False

    db_session.commit()

    response = client.post(
        "/api/v1/customer-auth/login",
        json={
            "email": customer_user.email,
            "password": customer_password
        }
    )

    assert response.status_code == 401


def test_get_current_customer(
    client,
    customer_user,
    customer_headers
):
    response = client.get(
        "/api/v1/customer-auth/me",
        headers=customer_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["id"] == customer_user.id
    assert data["name"] == customer_user.name
    assert data["email"] == customer_user.email
    assert data["role"] == "customer"
    assert data["is_active"] is True

    assert "password_hash" not in data


def test_customer_profile_without_token(client):
    response = client.get(
        "/api/v1/customer-auth/me"
    )

    assert response.status_code == 401


def test_customer_profile_invalid_token(client):
    response = client.get(
        "/api/v1/customer-auth/me",
        headers={
            "Authorization": "Bearer invalid.jwt.token"
        }
    )

    assert response.status_code == 401


def test_customer_profile_expired_token(
    client,
    customer_user
):
    now = datetime.now(timezone.utc)

    expired_token = jwt.encode(
        {
            "sub": str(customer_user.id),
            "type": "customer_access",
            "role": "customer",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1)
        },
        get_customer_jwt_secret(),
        algorithm="HS256"
    )

    response = client.get(
        "/api/v1/customer-auth/me",
        headers={
            "Authorization": f"Bearer {expired_token}"
        }
    )

    assert response.status_code == 401


def test_staff_token_cannot_access_customer_profile(
    client,
    admin_headers,
    agent_headers
):
    for headers in (admin_headers, agent_headers):
        response = client.get(
            "/api/v1/customer-auth/me",
            headers=headers
        )

        assert response.status_code == 401