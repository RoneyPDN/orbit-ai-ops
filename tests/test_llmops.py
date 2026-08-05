import json


def test_successful_ai_run_records_telemetry_and_evaluation(client):
    response = client.post("/api/ai/run", json={"question": "Qual e o panorama atual?"})

    assert response.status_code == 200
    result = response.json()
    assert "clientes" in result["answer"]
    # The deterministic local provider does not consume or estimate LLM tokens.
    assert result["telemetry"]["input_tokens"] == 0
    assert result["telemetry"]["output_tokens"] == 0
    assert result["telemetry"]["estimated_cost_usd"] == 0
    assert result["telemetry"]["latency_ms"] >= 0
    assert result["telemetry"]["tools"] == [
        "database.customers.read",
        "database.opportunities.read",
        "database.products.read",
        "database.orders.read",
    ]

    runs = client.get("/api/llmops/runs").json()
    run = next(item for item in runs if item["id"] == result["run_id"])
    assert run["trace_id"] == result["trace_id"]
    assert run["status"] == "success"
    assert run["prompt_version"] == "2.0.0"
    execution = json.loads(run["tools_json"])
    assert execution["intent"] == "business_overview"
    assert execution["route"] == "overview_query"
    assert execution["decision"] == "answered_from_local_data"
    assert execution["sources"] == ["customers", "opportunities", "products", "orders"]

    summary = client.get("/api/llmops/summary").json()
    assert summary["runs"] == 1
    assert summary["failures"] == 0
    assert summary["tokens"] == run["input_tokens"] + run["output_tokens"]


def test_failed_ai_run_is_still_observable(client):
    response = client.post(
        "/api/ai/run",
        json={"question": "Simule uma indisponibilidade", "force_failure": True},
    )

    assert response.status_code == 503
    detail = response.json()["detail"]
    run = next(item for item in client.get("/api/llmops/runs").json() if item["id"] == detail["run_id"])
    assert run["trace_id"] == detail["trace_id"]
    assert run["status"] == "failure"
    assert run["error_type"] == "RuntimeError"
    assert run["output_text"] is None
    assert client.get("/api/llmops/summary").json()["failures"] == 1


def test_feedback_is_linked_to_an_ai_run(client):
    run = client.post("/api/ai/run", json={"question": "Resuma o negocio"}).json()

    response = client.post(
        "/api/llmops/feedback",
        json={"run_id": run["run_id"], "rating": 5, "comment": "Metricas claras"},
    )

    assert response.status_code == 201
    assert response.json()["run_id"] == run["run_id"]
    assert response.json()["rating"] == 5


def test_feedback_rejects_unknown_run_and_invalid_rating(client):
    missing_run = client.post(
        "/api/llmops/feedback", json={"run_id": "missing", "rating": 4}
    )
    invalid_rating = client.post(
        "/api/llmops/feedback", json={"run_id": "missing", "rating": 6}
    )

    assert missing_run.status_code == 409
    assert invalid_rating.status_code == 422
