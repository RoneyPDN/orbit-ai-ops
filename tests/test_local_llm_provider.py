import json
from urllib.error import URLError

import pytest

import app.providers as providers
from app.providers import LocalProviderError, OllamaLocalProvider


class FakeHTTPResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


def _provider():
    return OllamaLocalProvider(
        base_url="http://ollama.test", model="gemma4:e2b", timeout=0.1
    )


def test_status_reports_runtime_and_configured_model_available(monkeypatch):
    def fake_urlopen(request, timeout):
        assert request.full_url == "http://ollama.test/api/tags"
        assert timeout == 0.1
        return FakeHTTPResponse({"models": [{"name": "gemma4:e2b"}]})

    monkeypatch.setattr(providers, "urlopen", fake_urlopen)

    status = _provider().status()

    assert status["runtime_available"] is True
    assert status["model_available"] is True
    assert status["active"] is True
    assert status["model"] == "gemma4:e2b"


def test_status_distinguishes_missing_runtime_from_missing_model(monkeypatch):
    monkeypatch.setattr(
        providers,
        "urlopen",
        lambda request, timeout: FakeHTTPResponse({"models": [{"name": "other:latest"}]}),
    )
    missing_model = _provider().status()
    assert missing_model["runtime_available"] is True
    assert missing_model["model_available"] is False
    assert missing_model["active"] is False

    def unavailable(request, timeout):
        raise URLError("connection refused")

    monkeypatch.setattr(providers, "urlopen", unavailable)
    unavailable_runtime = _provider().status()
    assert unavailable_runtime["runtime_available"] is False
    assert unavailable_runtime["model_available"] is False
    assert unavailable_runtime["active"] is False
    assert "Local runtime unavailable" in unavailable_runtime["message"]


def test_generate_sends_non_streaming_request_and_maps_usage(monkeypatch):
    def fake_urlopen(request, timeout):
        assert request.full_url == "http://ollama.test/api/generate"
        body = json.loads(request.data)
        assert body == {
            "model": "gemma4:e2b",
            "prompt": "Contexto factual",
            "stream": False,
            "think": False,
            "options": {"temperature": 0.1},
        }
        return FakeHTTPResponse(
            {
                "response": "  Resposta fundamentada.  ",
                "model": "gemma4:e2b",
                "created_at": "2026-08-04T12:00:00Z",
                "prompt_eval_count": 31,
                "eval_count": 12,
            }
        )

    monkeypatch.setattr(providers, "urlopen", fake_urlopen)

    result = _provider().generate("Contexto factual")

    assert result.text == "Resposta fundamentada."
    assert result.input_tokens == 31
    assert result.output_tokens == 12
    assert result.model_name == "gemma4:e2b"
    assert result.estimated_cost_usd == 0


@pytest.mark.parametrize("failure", [TimeoutError("timeout"), URLError("offline")])
def test_generate_wraps_timeout_and_transport_errors(monkeypatch, failure):
    def fail(request, timeout):
        raise failure

    monkeypatch.setattr(providers, "urlopen", fail)

    with pytest.raises(LocalProviderError, match="Local runtime unavailable"):
        _provider().generate("Pergunta")


def test_local_llm_run_persists_real_usage_and_provider_metadata(client, monkeypatch):
    def fake_urlopen(request, timeout):
        return FakeHTTPResponse(
            {
                "response": "A receita verificada consta nos dados internos.",
                "model": "gemma4:e2b",
                "created_at": "build-local-1",
                "prompt_eval_count": 44,
                "eval_count": 9,
            }
        )

    monkeypatch.setattr(providers, "urlopen", fake_urlopen)

    response = client.post(
        "/api/ai/run", json={"question": "Qual é a receita?", "provider": "local_llm"}
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["telemetry"]["provider"] == "ollama-local"
    assert payload["telemetry"]["model"] == "gemma4:e2b"
    assert payload["telemetry"]["input_tokens"] == 44
    assert payload["telemetry"]["output_tokens"] == 9
    assert payload["telemetry"]["estimated_cost_usd"] == 0
    assert payload["telemetry"]["local_compute_cost_not_measured"] is True

    run = next(
        item
        for item in client.get("/api/llmops/runs").json()
        if item["id"] == payload["run_id"]
    )
    assert run["model_provider"] == "ollama-local"
    assert run["model_name"] == "gemma4:e2b"
    assert run["model_version"] == "build-local-1"
    assert run["input_tokens"] == 44
    assert run["output_tokens"] == 9
    assert run["status"] == "success"


def test_local_llm_failure_is_persisted_and_deterministic_remains_default(client, monkeypatch):
    def timeout(request, timeout):
        raise TimeoutError("runtime timeout")

    monkeypatch.setattr(providers, "urlopen", timeout)
    failed = client.post(
        "/api/ai/run", json={"question": "Qual é a receita?", "provider": "local_llm"}
    )
    assert failed.status_code == 503
    detail = failed.json()["detail"]
    assert detail["error_type"] == "LocalProviderError"

    failed_run = next(
        item
        for item in client.get("/api/llmops/runs").json()
        if item["id"] == detail["run_id"]
    )
    assert failed_run["status"] == "failure"
    assert failed_run["error_type"] == "LocalProviderError"

    # Omitting ``provider`` must not call the unavailable runtime.
    fallback = client.post("/api/ai/run", json={"question": "Qual é a receita?"})
    assert fallback.status_code == 200
    assert fallback.json()["telemetry"]["provider"] == "local"
    assert fallback.json()["telemetry"]["input_tokens"] == 0
    assert fallback.json()["telemetry"]["output_tokens"] == 0
