import json

import app.providers as providers


QUESTION = "Faça um diagnóstico executivo da empresa, receita, pipeline, estoque e principais riscos"


class FakeResponse:
    def __init__(self, payload): self.payload = payload
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self): return json.dumps(self.payload).encode()


def test_composite_diagnosis_grounds_all_executive_domains(client):
    response = client.post("/api/ai/run", json={"question": QUESTION})

    assert response.status_code == 200
    result = response.json()
    interpretation = result["interpretation"]
    assert interpretation["intent"] == "executive_diagnosis"
    assert interpretation["route"] == "multi_domain_executive_query"
    assert interpretation["routes_consulted"] == [
        "revenue_summary", "opportunity_pipeline", "stock_status", "cashflow_risk"
    ]
    assert set(interpretation["sources"]) == {
        "orders", "opportunities", "products", "accounts_payable", "accounts_receivable"
    }
    for section in ("Receita:", "Pipeline:", "Estoque:", "Caixa:", "Riscos detectados:"):
        assert section in result["answer"]

    detail = client.get(f"/api/llmops/runs/{result['run_id']}").json()
    assert detail["execution"]["routes_consulted"] == interpretation["routes_consulted"]
    assert len(detail["execution"]["tools"]) == 5


def test_gemma_receives_structured_multi_source_facts(client, monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured.update(json.loads(request.data))
        return FakeResponse({"response": "Síntese executiva baseada nos fatos.", "model": "gemma4:e2b",
                             "created_at": "local-test", "prompt_eval_count": 120, "eval_count": 8})

    monkeypatch.setattr(providers, "urlopen", fake_urlopen)
    response = client.post("/api/ai/run", json={"question": QUESTION, "provider": "local_llm"})

    assert response.status_code == 200
    assert captured["model"] == "gemma4:e2b"
    assert captured["think"] is False
    for fact in ("Receita:", "Pipeline:", "Estoque:", "Caixa:", "Riscos detectados:"):
        assert fact in captured["prompt"]
    assert response.json()["telemetry"]["input_tokens"] == 120
