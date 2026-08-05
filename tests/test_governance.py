import json

import pytest


@pytest.fixture
def operations_client(raw_client):
    response = raw_client.post(
        "/api/auth/login",
        json={"email": "ops@orbit.local", "password": "orbit-ops"},
    )
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "operations"
    return raw_client


def test_health_and_readiness_are_public(raw_client):
    health = raw_client.get("/health")
    ready = raw_client.get("/ready")

    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert ready.status_code == 200
    assert ready.json() == {
        "status": "ready",
        "checks": {"database": "ok", "external_connectors": "not_required"},
    }


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/api/suppliers", {"name": "Fornecedor bloqueado"}),
        (
            "/api/purchases",
            {
                "supplier_id": 1,
                "due_date": "2026-10-01",
                "items": [{"product_id": 1, "quantity": 1, "unit_cost": 10}],
            },
        ),
        (
            "/api/finance/payables",
            {"description": "Despesa bloqueada", "amount": 10, "due_date": "2026-10-01"},
        ),
        (
            "/api/finance/receivables",
            {"description": "Receita bloqueada", "amount": 10, "due_date": "2026-10-01"},
        ),
    ],
)
def test_operations_role_cannot_mutate_admin_resources(operations_client, path, payload):
    response = operations_client.post(path, json=payload)

    assert response.status_code == 403
    assert "not authorized" in response.json()["detail"]


def test_operations_can_read_business_data_but_not_audit(operations_client):
    assert operations_client.get("/api/products").status_code == 200
    assert operations_client.get("/api/finance/overview").status_code == 200
    assert operations_client.get("/api/recommendations").status_code == 200
    assert operations_client.get("/api/audit").status_code == 403


def test_admin_mutation_is_written_to_audit_log(client):
    created = client.post(
        "/api/suppliers",
        json={"name": "Auditável Ltda", "tax_id": "01.020.030/0001-40"},
    )
    assert created.status_code == 201

    entries = client.get("/api/audit").json()
    entry = next(item for item in entries if item["resource"] == "/api/suppliers")
    assert entry["actor_email"] == "admin@orbit.local"
    assert entry["action"] == "POST"
    assert entry["status_code"] == 201
    assert json.loads(entry["details_json"]) == {}


def test_denied_mutation_is_also_audited(operations_client):
    denied = operations_client.post("/api/suppliers", json={"name": "Sem permissão"})
    assert denied.status_code == 403

    # Switch the same test browser back to admin to inspect the protected trail.
    login = operations_client.post(
        "/api/auth/login",
        json={"email": "admin@orbit.local", "password": "orbit-demo"},
    )
    assert login.status_code == 200
    entries = operations_client.get("/api/audit").json()
    denied_entry = next(
        item
        for item in entries
        if item["actor_email"] == "ops@orbit.local" and item["resource"] == "/api/suppliers"
    )
    assert denied_entry["status_code"] == 403


def test_refresh_exposes_transparent_inventory_and_next_best_action_heuristics(client):
    response = client.post("/api/recommendations/refresh")

    assert response.status_code == 200
    result = response.json()
    assert result["method"] == "deterministic_heuristics_not_ml"
    assert result["created"] >= 2
    recommendations = client.get("/api/recommendations").json()
    categories = {item["category"] for item in recommendations}
    assert {"inventory", "next_best_action"} <= categories
    assert all(item["status"] == "pending" for item in recommendations)

    run = client.get(f"/api/llmops/runs/{result['run_id']}").json()
    assert run["model_provider"] == "local"
    assert run["estimated_cost_usd"] == 0
    assert run["input_tokens"] == 0
    assert run["output_tokens"] == 0
    assert run["execution"]["heuristic"] is True
    assert run["execution"]["ml_model"] is False
    assert run["execution"]["decision"] == "human_approval_required"


def test_negative_cashflow_rule_uses_internal_ledger(client):
    payable = client.post(
        "/api/finance/payables",
        json={
            "description": "Compromisso extraordinário",
            "amount": 100_000,
            "due_date": "2026-10-01",
        },
    )
    assert payable.status_code == 201

    assert client.post("/api/recommendations/refresh").status_code == 200
    cashflow = next(
        item
        for item in client.get("/api/recommendations").json()
        if item["category"] == "cashflow"
    )
    assert cashflow["severity"] == "high"
    assert cashflow["status"] == "pending"
    assert "caixa" in cashflow["title"].lower()


@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_human_decision_updates_state_audit_and_telemetry(client, decision):
    client.post("/api/recommendations/refresh")
    pending = next(
        item for item in client.get("/api/recommendations").json() if item["status"] == "pending"
    )

    response = client.post(f"/api/recommendations/{pending['id']}/{decision}")
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == decision
    assert result["business_action_executed"] is False
    updated = next(
        item for item in client.get("/api/recommendations").json() if item["id"] == pending["id"]
    )
    assert updated["status"] == decision
    assert updated["decided_by"] == 1
    assert updated["decided_at"] is not None

    repeated = client.post(f"/api/recommendations/{pending['id']}/{decision}")
    assert repeated.status_code == 409

    run = client.get(f"/api/llmops/runs/{result['run_id']}").json()
    assert run["model_provider"] == "human"
    assert run["execution"]["human_in_the_loop"] is True
    assert run["execution"]["business_action_executed"] is False
    assert run["execution"]["decision"] == decision

    entries = client.get("/api/audit").json()
    resource = f"/api/recommendations/{pending['id']}/{decision}"
    assert any(item["resource"] == resource and item["status_code"] == 200 for item in entries)
    assert any(item["resource"] == resource and item["status_code"] == 409 for item in entries)


def test_operations_can_refresh_and_decide_recommendations(operations_client):
    refreshed = operations_client.post("/api/recommendations/refresh")
    assert refreshed.status_code == 200
    pending = next(
        item
        for item in operations_client.get("/api/recommendations").json()
        if item["status"] == "pending"
    )

    decided = operations_client.post(f"/api/recommendations/{pending['id']}/approved")
    assert decided.status_code == 200
    assert decided.json()["status"] == "approved"


def test_recommendation_endpoints_require_authentication(raw_client):
    assert raw_client.get("/api/recommendations").status_code == 401
    assert raw_client.post("/api/recommendations/refresh").status_code == 401
    assert raw_client.post("/api/recommendations/1/approved").status_code == 401

