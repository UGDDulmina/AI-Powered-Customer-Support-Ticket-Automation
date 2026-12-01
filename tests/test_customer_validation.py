def test_create_customer_invalid_email(
    client,
    admin_headers
):
    response = client.post(
        "/api/v1/customers",
        json={
            "name": "John",
            "email": "invalid-email"
        },
        headers=admin_headers
    )

    assert response.status_code == 422, response.text
    assert "detail" in response.json()


def test_create_customer_missing_name(
    client,
    admin_headers
):
    response = client.post(
        "/api/v1/customers",
        json={
            "email": "john@example.com"
        },
        headers=admin_headers
    )

    assert response.status_code == 422, response.text
    assert "detail" in response.json()