"""Provider boundary for future real LLM integrations.

Implementations must return usage data; orchestration persists it in ``ai_runs``.
The milestone ships only DeterministicLocalProvider and needs no credentials.
"""
from dataclasses import dataclass
from typing import Protocol
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.config import settings


@dataclass
class ProviderResult:
    text: str
    input_tokens: int
    output_tokens: int
    model_name: str
    model_version: str
    estimated_cost_usd: float


class AIProvider(Protocol):
    def generate(self, prompt: str) -> ProviderResult: ...


class DeterministicLocalProvider:
    """Reproducible demo adapter; it does not claim to be an LLM."""
    def generate(self, prompt: str) -> ProviderResult:
        text = prompt
        input_tokens = max(1, len(prompt.split()) * 2)
        output_tokens = max(1, len(text.split()) * 2)
        return ProviderResult(text, input_tokens, output_tokens, "deterministic-demo", "1.0", 0.0)


class LocalProviderError(RuntimeError):
    pass


class OllamaLocalProvider:
    """Credential-free adapter for an Ollama-compatible localhost runtime."""
    provider_name = "ollama-local"

    def __init__(self, base_url: str | None = None, model: str | None = None, timeout: float | None = None):
        self.base_url = (base_url or settings.local_llm_base_url).rstrip("/")
        self.model = model or settings.local_llm_model
        self.timeout = timeout or settings.local_llm_timeout_seconds

    def _json(self, path: str, payload: dict | None = None) -> dict:
        body = json.dumps(payload).encode() if payload is not None else None
        request = Request(self.base_url + path, data=body, headers={"Content-Type": "application/json"},
                          method="POST" if body is not None else "GET")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode())
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise LocalProviderError(f"Local runtime unavailable: {type(exc).__name__}") from exc

    def status(self) -> dict:
        try:
            models = self._json("/api/tags").get("models", [])
            names = [item.get("name") or item.get("model") for item in models]
            available = self.model in names
            return {"provider": self.provider_name, "base_url": self.base_url, "model": self.model,
                    "runtime_available": True, "model_available": available, "active": available,
                    "message": "Modelo local pronto" if available else "Runtime disponível; modelo configurado não encontrado"}
        except LocalProviderError as exc:
            return {"provider": self.provider_name, "base_url": self.base_url, "model": self.model,
                    "runtime_available": False, "model_available": False, "active": False, "message": str(exc)}

    def generate(self, prompt: str) -> ProviderResult:
        response = self._json("/api/generate", {"model": self.model, "prompt": prompt, "stream": False, "think": False,
          "options": {"temperature": 0.1}})
        if not response.get("response"):
            raise LocalProviderError("Local runtime returned an empty response")
        return ProviderResult(text=response["response"].strip(), input_tokens=int(response.get("prompt_eval_count", 0)),
          output_tokens=int(response.get("eval_count", 0)), model_name=response.get("model", self.model),
          model_version=response.get("created_at", "local"), estimated_cost_usd=0.0)
