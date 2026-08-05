def test_order_calculates_total_and_decrements_stock(client):
    before = next(product for product in client.get("/api/products").json() if product["id"] == 1)

    response = client.post(
        "/api/orders",
        json={"customer_id": 1, "items": [{"product_id": 1, "quantity": 2}]},
    )

    assert response.status_code == 201
    assert response.json()["total"] == before["price"] * 2
    after = next(product for product in client.get("/api/products").json() if product["id"] == 1)
    assert after["stock"] == before["stock"] - 2
    assert any(order["id"] == response.json()["id"] for order in client.get("/api/orders").json())


def test_insufficient_stock_does_not_create_order_or_change_stock(client):
    before_products = client.get("/api/products").json()
    before_orders = client.get("/api/orders").json()
    stock = next(product["stock"] for product in before_products if product["id"] == 2)

    response = client.post(
        "/api/orders",
        json={"customer_id": 1, "items": [{"product_id": 2, "quantity": stock + 1}]},
    )

    assert response.status_code == 409
    assert client.get("/api/orders").json() == before_orders
    assert client.get("/api/products").json() == before_products


def test_order_with_unknown_customer_returns_not_found(client):
    response = client.post(
        "/api/orders",
        json={"customer_id": 99999, "items": [{"product_id": 1, "quantity": 1}]},
    )

    assert response.status_code == 404

