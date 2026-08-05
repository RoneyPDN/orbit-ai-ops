import pytest


def ask(client, question: str) -> dict:
    response = client.post("/api/ai/run", json={"question": question})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    ("question", "intent", "source", "expected"),
    [
        ("Quantos clientes temos por segmento?", "customer_summary", "customers", "2 cliente"),
        ("Como est\u00e1 o pipeline de oportunidades?", "opportunity_pipeline", "opportunities", "33000.00"),
        ("Mostre o cat\u00e1logo de produtos e pre\u00e7os", "product_catalog", "products", "AI-START"),
        ("Quantos pedidos foram registrados?", "orders_summary", "orders", "0 registro"),
        ("Qual \u00e9 a receita total?", "revenue_summary", "orders", "R$ 0.00"),
        ("Como est\u00e1 o estoque?", "stock_status", "products", "78 unidade"),
    ],
)
def test_pt_br_business_questions_are_routed_and_grounded(
    client, question, intent, source, expected
):
    result = ask(client, question)

    assert result["interpretation"]["intent"] == intent
    assert source in result["interpretation"]["sources"]
    assert result["interpretation"]["decision"] == "answered_from_local_data"
    assert expected in result["answer"]


def test_specific_customer_question_uses_only_that_entity(client):
    result = ask(client, "Qual o pipeline da cliente Acme Brasil?")

    assert result["interpretation"]["intent"] == "opportunity_pipeline"
    assert result["interpretation"]["entities"] == [
        {"type": "customer", "id": 1, "name": "Acme Brasil"}
    ]
    assert "Acme Brasil" in result["answer"]
    assert "25000.00" in result["answer"]


def test_specific_product_question_handles_accents_and_sku(client):
    by_name = ask(client, "Qual \u00e9 o estoque do AI Scale?")
    by_sku = ask(client, "Qual o pre\u00e7o do SKU OPS-ADD?")

    assert by_name["interpretation"]["intent"] == "stock_status"
    assert by_name["interpretation"]["entities"][0]["sku"] == "AI-SCALE"
    assert "8 unidade" in by_name["answer"]
    assert by_sku["interpretation"]["intent"] == "product_catalog"
    assert by_sku["interpretation"]["entities"][0]["sku"] == "OPS-ADD"
    assert "790.00" in by_sku["answer"]


def test_revenue_and_orders_reflect_created_business_data(client):
    order = client.post(
        "/api/orders",
        json={"customer_id": 1, "items": [{"product_id": 1, "quantity": 2}]},
    )
    assert order.status_code == 201

    revenue = ask(client, "Qual foi o faturamento da Acme Brasil?")
    orders = ask(client, "Quantos pedidos a Acme Brasil fez?")

    assert "R$ 2980.00" in revenue["answer"]
    assert revenue["interpretation"]["entities"][0]["name"] == "Acme Brasil"
    assert "1 registro" in orders["answer"]
    assert "2980.00" in orders["answer"]


def test_unsupported_question_requests_clarification_without_querying_sources(client):
    result = ask(client, "Qual \u00e9 a previs\u00e3o do tempo para amanh\u00e3?")

    assert result["interpretation"] == {
        "intent": "unsupported",
        "route": "no_supported_intent",
        "sources": [],
        "entities": [],
        "decision": "clarification_requested",
    }
    assert "clientes" in result["answer"]
    assert result["telemetry"]["tools"] == []


def test_multi_topic_question_follows_documented_deterministic_priority(client):
    result = ask(client, "Mostre clientes e estoque")

    assert result["interpretation"]["intent"] == "stock_status"
    assert result["interpretation"]["route"] == "inventory_query"
    assert result["interpretation"]["sources"] == ["products"]


def test_run_detail_records_local_route_sources_decision_and_zero_cost(client):
    result = ask(client, "Qual \u00e9 o estoque do AI Scale?")
    detail_response = client.get(f"/api/llmops/runs/{result['run_id']}")

    assert detail_response.status_code == 200
    detail = detail_response.json()
    assert detail["status"] == "success"
    assert detail["model_provider"] == "local"
    assert detail["input_tokens"] == 0
    assert detail["output_tokens"] == 0
    assert detail["estimated_cost_usd"] == 0
    assert detail["latency_ms"] >= 0
    assert detail["execution"] == {
        "tools": ["database.products.read"],
        "steps": ["normalize", "route_intent", "query_allowlist", "format_answer"],
        "intent": "stock_status",
        "route": "inventory_query",
        "sources": ["products"],
        "entities": [{"type": "product", "id": 2, "sku": "AI-SCALE"}],
        "decision": "answered_from_local_data",
    }
    assert detail["evaluations"][0]["metric"] == "route_supported"
    assert detail["evaluations"][0]["score"] == 1.0


def test_unsupported_run_has_negative_rule_evaluation(client):
    result = ask(client, "Explique computa\u00e7\u00e3o qu\u00e2ntica")
    detail = client.get(f"/api/llmops/runs/{result['run_id']}").json()

    assert detail["execution"]["intent"] == "unsupported"
    assert detail["evaluations"][0]["metric"] == "route_supported"
    assert detail["evaluations"][0]["score"] == 0.0
