def test_stock_risk_graph_takes_healthy_branch_and_records_execution(client):
    response = client.post("/api/ai/stock-risk/1")

    assert response.status_code == 200
    payload = response.json()
    assert payload["graph"] == "stock-risk-v1"
    assert payload["result"]["risk"] == "low"
    assert payload["telemetry"]["nodes"] == ["load_context", "assess_risk", "healthy"]
    assert payload["telemetry"]["cost_usd"] == 0
    assert payload["telemetry"]["tokens"] == 0

    detail = client.get(f"/api/llmops/runs/{payload['run_id']}")
    assert detail.status_code == 200
    run = detail.json()
    assert run["use_case"] == "stock_risk_graph"
    assert run["execution"]["decision"] == "low"
    assert run["execution"]["tools"] == ["inventory.read", "sales.aggregate"]
    assert run["evaluations"][0]["metric"] == "recommendation_present"
    assert run["evaluations"][0]["score"] == 1.0


def test_stock_risk_graph_uses_sales_and_inventory_for_restock_branch(client):
    order = client.post(
        "/api/orders",
        json={"customer_id": 1, "items": [{"product_id": 2, "quantity": 7}]},
    )
    assert order.status_code == 201

    response = client.post("/api/ai/stock-risk/2")

    assert response.status_code == 200
    payload = response.json()
    assert payload["result"]["current_stock"] == 1
    assert payload["result"]["units_sold"] == 7
    assert payload["result"]["risk"] == "high"
    assert payload["telemetry"]["nodes"] == ["load_context", "assess_risk", "recommend"]
    assert "Repor" in payload["result"]["recommendation"]


def test_stock_risk_graph_returns_not_found_for_unknown_product(client):
    response = client.post("/api/ai/stock-risk/99999")

    assert response.status_code == 404
