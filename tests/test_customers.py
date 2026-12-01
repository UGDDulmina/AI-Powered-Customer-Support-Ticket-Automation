from app.models.customer import Customer


def test_create_customer(
    client,
    sample_customer,
    db_session,
    admin_headers
):
    response = client.post(
        "/api/v1/customers",
        json=sample_customer,
        headers=admin_headers
    )

    assert response.status_code == 201, response.text

    customer_id = response.json()["id"]

    customer = db_session.get(Customer, customer_id)

    assert customer is not None
    assert customer.email == sample_customer["email"]
    assert customer.name == sample_customer["name"]


def test_duplicate_customer_email(
    client,
    sample_customer,
    admin_headers
):
    first_response = client.post(
        "/api/v1/customers",
        json=sample_customer,
        headers=admin_headers
    )

    assert first_response.status_code == 201, first_response.text

    second_response = client.post(
        "/api/v1/customers",
        json=sample_customer,
        headers=admin_headers
    )

    assert second_response.status_code == 409, second_response.text


def test_get_customer_by_id(
    client,
    created_customer,
    admin_headers
):
    customer_id = created_customer["id"]

    response = client.get(
        f"/api/v1/customers/{customer_id}",
        headers=admin_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["id"] == customer_id
    assert data["email"] == created_customer["email"]


def test_get_nonexistent_customer(
    client,
    admin_headers
):
    response = client.get(
        "/api/v1/customers/999999999",
        headers=admin_headers
    )

    assert response.status_code == 404, response.text


def test_update_customer(
    client,
    created_customer,
    admin_headers,
    db_session
):
    customer_id = created_customer["id"]

    update_data = {
        "name": "John Williams",
        "email": created_customer["email"]
    }

    response = client.put(
        f"/api/v1/customers/{customer_id}",
        json=update_data,
        headers=admin_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["name"] == "John Williams"
    assert data["email"] == created_customer["email"]

    db_session.expire_all()

    customer = db_session.get(Customer, customer_id)

    assert customer is not None
    assert customer.name == "John Williams"


def test_delete_customer(
    client,
    created_customer,
    admin_headers
):
    customer_id = created_customer["id"]

    response = client.delete(
        f"/api/v1/customers/{customer_id}",
        headers=admin_headers
    )

    assert response.status_code in (200, 204), response.text

    get_response = client.get(
        f"/api/v1/customers/{customer_id}",
        headers=admin_headers
    )

    assert get_response.status_code == 404, get_response.text


def test_get_all_customers(
    client,
    created_customer,
    admin_headers
):
    customer_id = created_customer["id"]

    response = client.get(
        "/api/v1/customers",
        headers=admin_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    customer_ids = [
        customer["id"]
        for customer in data
    ]

    assert customer_id in customer_ids