def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0"}


def test_create_and_list_customer_opportunity_and_product(client):
    customer_response = client.post(
        "/api/customers",
        json={"name": "Nova Industria", "email": "compras@nova.test", "segment": "Enterprise"},
    )
    assert customer_response.status_code == 201
    customer = customer_response.json()

    opportunity_response = client.post(
        "/api/opportunities",
        json={
            "customer_id": customer["id"],
            "title": "Automacao comercial",
            "value": 12000,
            "stage": "proposal",
            "probability": 0.65,
        },
    )
    assert opportunity_response.status_code == 201

    product_response = client.post(
        "/api/products",
        json={"sku": "CUSTOM-01", "name": "Custom AI", "price": 125.5, "stock": 7},
    )
    assert product_response.status_code == 201

    customers = client.get("/api/customers").json()
    opportunities = client.get("/api/opportunities").json()
    products = client.get("/api/products").json()
    assert any(item["email"] == "compras@nova.test" for item in customers)
    assert any(
        item["title"] == "Automacao comercial" and item["customer_name"] == "Nova Industria"
        for item in opportunities
    )
    assert any(item["sku"] == "CUSTOM-01" for item in products)


def test_duplicate_customer_returns_conflict(client):
    payload = {"name": "Duplicado", "email": "same@test.local"}

    assert client.post("/api/customers", json=payload).status_code == 201
    response = client.post("/api/customers", json=payload)

    assert response.status_code == 409


def test_validation_rejects_invalid_business_payload(client):
    response = client.post(
        "/api/products",
        json={"sku": "INVALID", "name": "Invalid", "price": -1, "stock": -2},
    )

    assert response.status_code == 422

