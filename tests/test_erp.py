import pytest


@pytest.mark.parametrize(
    "path",
    [
        "/api/suppliers",
        "/api/purchases",
        "/api/finance/payables",
        "/api/finance/receivables",
        "/api/finance/overview",
        "/api/integrations/status",
    ],
)
def test_erp_endpoints_require_authentication(raw_client, path):
    response = raw_client.get(path)

    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required"}


def test_create_and_list_supplier(client):
    response = client.post(
        "/api/suppliers",
        json={
            "name": "Vertex Componentes",
            "tax_id": "11.222.333/0001-44",
            "email": "compras@vertex.test",
            "status": "active",
        },
    )

    assert response.status_code == 201
    supplier = response.json()
    assert supplier["name"] == "Vertex Componentes"
    assert supplier["status"] == "active"
    assert any(item["id"] == supplier["id"] for item in client.get("/api/suppliers").json())


def test_supplier_rejects_duplicate_tax_id(client):
    payload = {"name": "Fornecedor A", "tax_id": "55.444.333/0001-22"}
    assert client.post("/api/suppliers", json=payload).status_code == 201

    duplicate = client.post(
        "/api/suppliers", json={"name": "Fornecedor B", "tax_id": payload["tax_id"]}
    )

    assert duplicate.status_code == 409


def test_received_purchase_increases_stock_and_creates_payable(client):
    product_before = next(item for item in client.get("/api/products").json() if item["id"] == 1)
    payables_before = client.get("/api/finance/payables").json()

    response = client.post(
        "/api/purchases",
        json={
            "supplier_id": 1,
            "due_date": "2026-09-15",
            "items": [{"product_id": 1, "quantity": 7, "unit_cost": 321.5}],
        },
    )

    assert response.status_code == 201
    purchase = response.json()
    assert purchase["status"] == "received"
    assert purchase["total"] == 2250.5
    assert any(item["id"] == purchase["id"] for item in client.get("/api/purchases").json())
    product_after = next(item for item in client.get("/api/products").json() if item["id"] == 1)
    assert product_after["stock"] == product_before["stock"] + 7
    new_payable = next(
        item for item in client.get("/api/finance/payables").json() if item["id"] == purchase["payable_id"]
    )
    assert len(client.get("/api/finance/payables").json()) == len(payables_before) + 1
    assert new_payable["amount"] == purchase["total"]
    assert new_payable["supplier_id"] == 1
    assert new_payable["purchase_order_id"] == purchase["id"]


def test_invalid_purchase_rolls_back_purchase_stock_and_payable(client):
    products_before = client.get("/api/products").json()
    purchases_before = client.get("/api/purchases").json()
    payables_before = client.get("/api/finance/payables").json()

    response = client.post(
        "/api/purchases",
        json={
            "supplier_id": 1,
            "due_date": "2026-09-20",
            "items": [
                {"product_id": 1, "quantity": 3, "unit_cost": 10},
                {"product_id": 99999, "quantity": 1, "unit_cost": 10},
            ],
        },
    )

    assert response.status_code == 404
    assert client.get("/api/products").json() == products_before
    assert client.get("/api/purchases").json() == purchases_before
    assert client.get("/api/finance/payables").json() == payables_before


@pytest.mark.parametrize("supplier_id", [99999])
def test_purchase_rejects_unknown_supplier_without_side_effects(client, supplier_id):
    before = client.get("/api/purchases").json()
    response = client.post(
        "/api/purchases",
        json={
            "supplier_id": supplier_id,
            "due_date": "2026-09-20",
            "items": [{"product_id": 1, "quantity": 1, "unit_cost": 10}],
        },
    )

    assert response.status_code == 404
    assert client.get("/api/purchases").json() == before


def test_manual_payable_and_receivable_feed_cashflow_overview(client):
    before = client.get("/api/finance/overview").json()
    payable = client.post(
        "/api/finance/payables",
        json={
            "supplier_id": 1,
            "description": "Frete de componentes",
            "amount": 250,
            "due_date": "2026-10-05",
            "status": "open",
        },
    )
    receivable = client.post(
        "/api/finance/receivables",
        json={
            "customer_id": 1,
            "description": "Parcela de implantação",
            "amount": 1000,
            "due_date": "2026-10-02",
            "status": "open",
        },
    )

    assert payable.status_code == 201
    assert receivable.status_code == 201
    overview = client.get("/api/finance/overview").json()
    assert overview["source"] == "native_internal_ledger"
    assert overview["accounts_payable"]["open_amount"] == pytest.approx(
        before["accounts_payable"]["open_amount"] + 250
    )
    assert overview["accounts_receivable"]["open_amount"] == pytest.approx(
        before["accounts_receivable"]["open_amount"] + 1000
    )
    assert overview["projected_balance"] == pytest.approx(before["projected_balance"] + 750)
    assert any(item["description"] == "Frete de componentes" for item in overview["timeline"])
    assert any(item["description"] == "Parcela de implantação" for item in overview["timeline"])


def test_sale_creates_matching_receivable(client):
    order = client.post(
        "/api/orders",
        json={"customer_id": 1, "items": [{"product_id": 1, "quantity": 2}]},
    )

    assert order.status_code == 201
    receivable = next(
        item
        for item in client.get("/api/finance/receivables").json()
        if item["order_id"] == order.json()["id"]
    )
    assert receivable["amount"] == order.json()["total"]
    assert receivable["status"] == "open"
    assert receivable["customer_id"] == 1


def test_financial_entries_validate_status_amount_and_foreign_keys(client):
    invalid_status = client.post(
        "/api/finance/payables",
        json={"description": "Teste", "amount": 10, "due_date": "2026-10-01", "status": "unknown"},
    )
    negative_amount = client.post(
        "/api/finance/receivables",
        json={"description": "Teste", "amount": -1, "due_date": "2026-10-01"},
    )
    unknown_customer = client.post(
        "/api/finance/receivables",
        json={"customer_id": 99999, "description": "Teste", "amount": 1, "due_date": "2026-10-01"},
    )

    assert invalid_status.status_code == 422
    assert negative_amount.status_code == 422
    assert unknown_customer.status_code == 409


def test_external_integration_status_is_explicitly_disabled(client):
    response = client.get("/api/integrations/status")

    assert response.status_code == 200
    assert response.json()["connected"] is False
