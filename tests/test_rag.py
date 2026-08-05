import json

import pytest

import app.providers as providers
import app.rag as rag
from app.db import rows


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


@pytest.fixture
def operations_client(raw_client):
    response = raw_client.post(
        "/api/auth/login",
        json={"email": "ops@orbit.local", "password": "orbit-ops"},
    )
    assert response.status_code == 200
    return raw_client


def test_chunking_has_overlap_and_hash_embedding_is_deterministic():
    words = [f"word-{index}" for index in range(250)]
    chunks = rag.chunk_text(" ".join(words))

    assert len(chunks) == 3
    assert chunks[0].split()[-20:] == chunks[1].split()[:20]
    assert rag.embed("politica garantia") == rag.embed("politica garantia")
    assert len(rag.embed("politica garantia")) == 256


def test_inline_ingestion_persists_chunks_embeddings_and_deduplicates(client):
    content = " ".join(["garantia"] * 130 + ["devolucao"] * 30)
    first = client.post(
        "/api/knowledge/documents",
        json={"title": "Politica de garantia", "content": content},
    )
    duplicate = client.post(
        "/api/knowledge/documents",
        json={"title": "Copia", "content": content},
    )

    assert first.status_code == 201
    assert first.json()["chunk_count"] == 2
    assert first.json()["embedding_version"] == "hashing-vector-v1-256"
    assert first.json()["index_version"] == "orbit-knowledge-v1"
    assert duplicate.status_code == 201
    assert duplicate.json()["deduplicated"] is True
    stored = rows(
        "SELECT embedding_json,embedding_version,index_version FROM knowledge_chunks "
        "WHERE document_id=? ORDER BY chunk_index",
        (first.json()["id"],),
    )
    assert len(stored) == 2
    assert len(json.loads(stored[0]["embedding_json"])) == 256
    assert stored[0]["embedding_version"] == "hashing-vector-v1-256"
    assert stored[0]["index_version"] == "orbit-knowledge-v1"


def test_retrieval_returns_grounded_answer_citations_and_llmops_metadata(client):
    created = client.post(
        "/api/knowledge/documents",
        json={
            "title": "Manual Zeta",
            "content": "O procedimento zeta exige aprovacao dupla antes da devolucao especial.",
        },
    )
    assert created.status_code == 201

    response = client.post(
        "/api/ai/run", json={"question": "Qual e o procedimento zeta de devolucao?"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["interpretation"]["intent"] == "knowledge_rag"
    assert "[Fonte: Manual Zeta" in payload["answer"]

    detail = client.get(f"/api/llmops/runs/{payload['run_id']}").json()
    execution = detail["execution"]
    assert execution["data_plane"] == "unstructured_knowledge"
    assert execution["retrieved_chunks"] >= 1
    assert execution["embedding_version"] == "hashing-vector-v1-256"
    assert execution["index_version"] == "orbit-knowledge-v1"
    assert any(item["title"] == "Manual Zeta" for item in execution["citations"])
    assert detail["evaluations"][0]["metric"] == "retrieval_has_citations"
    assert detail["evaluations"][0]["score"] == 1.0


def test_status_is_transparent_about_persistent_hashing_fallback(client):
    status = client.get("/api/knowledge/status")

    assert status.status_code == 200
    payload = status.json()
    assert payload["vector_store"] == "sqlite-persistent-cosine"
    assert payload["embedding_provider"] == "local-feature-hashing"
    assert payload["semantic_embedding_model_available"] is False
    assert "fallback" in payload["message"]


def test_only_admin_can_ingest_but_operations_can_query_authorized_documents(
    operations_client,
):
    denied = operations_client.post(
        "/api/knowledge/documents",
        json={"title": "Blocked", "content": "manual blocked"},
    )
    assert denied.status_code == 403

    operations_client.post(
        "/api/auth/login",
        json={"email": "admin@orbit.local", "password": "orbit-demo"},
    )
    allowed = operations_client.post(
        "/api/knowledge/documents",
        json={
            "title": "Manual operacional omega",
            "content": "O procedimento omega determina conferencia do lote recebido.",
            "access_role": "all",
        },
    )
    restricted = operations_client.post(
        "/api/knowledge/documents",
        json={
            "title": "Contrato restrito admin",
            "content": "O contrato sigiloso quasar possui clausula reservada.",
            "access_role": "admin",
        },
    )
    assert allowed.status_code == restricted.status_code == 201

    operations_client.post(
        "/api/auth/login",
        json={"email": "ops@orbit.local", "password": "orbit-ops"},
    )
    visible_titles = {
        item["title"] for item in operations_client.get("/api/knowledge/documents").json()
    }
    assert "Manual operacional omega" in visible_titles
    assert "Contrato restrito admin" not in visible_titles
    query = operations_client.post(
        "/api/ai/run", json={"question": "Qual e o procedimento omega do manual?"}
    )
    assert query.status_code == 200
    assert "Manual operacional omega" in query.json()["answer"]


@pytest.mark.parametrize("unsafe_path", ["../README.md", "../../outside.txt", "image.png"])
def test_file_ingestion_rejects_traversal_and_unsupported_suffix(client, unsafe_path):
    response = client.post(
        "/api/knowledge/documents",
        json={"title": "Arquivo inseguro", "file_path": unsafe_path},
    )
    assert response.status_code == 400


def test_safe_local_text_file_ingestion(client, tmp_path, monkeypatch):
    knowledge = tmp_path / "knowledge"
    knowledge.mkdir()
    (knowledge / "policy.txt").write_text(
        "A politica aurora permite troca em ate sete dias.", encoding="utf-8"
    )
    monkeypatch.setattr(rag, "KNOWLEDGE_ROOT", knowledge)

    response = client.post(
        "/api/knowledge/documents",
        json={"title": "Politica Aurora", "file_path": "policy.txt"},
    )
    assert response.status_code == 201
    assert response.json()["deduplicated"] is False
    document = next(
        item
        for item in client.get("/api/knowledge/documents").json()
        if item["title"] == "Politica Aurora"
    )
    assert document["source_type"] == "file"
    assert document["source_name"] == "policy.txt"


def test_gemma_synthesis_receives_retrieved_chunks_and_citation_instruction(
    client, monkeypatch
):
    client.post(
        "/api/knowledge/documents",
        json={
            "title": "Politica Boreal",
            "content": "A politica boreal exige protocolo para toda devolucao.",
        },
    )
    captured = {}

    def fake_urlopen(request, timeout):
        captured.update(json.loads(request.data))
        return FakeResponse(
            {
                "response": "Use protocolo para devolucao [Fonte: Politica Boreal].",
                "model": "gemma4:e2b",
                "created_at": "rag-test",
                "prompt_eval_count": 51,
                "eval_count": 11,
            }
        )

    monkeypatch.setattr(providers, "urlopen", fake_urlopen)
    response = client.post(
        "/api/ai/run",
        json={
            "question": "O que diz a politica boreal sobre devolucao?",
            "provider": "local_llm",
        },
    )

    assert response.status_code == 200
    assert "SOMENTE os fatos fornecidos" in captured["prompt"]
    assert "Politica Boreal" in captured["prompt"]
    assert "Preserve as cita" in captured["prompt"]
    detail = client.get(f"/api/llmops/runs/{response.json()['run_id']}").json()
    assert detail["model_provider"] == "ollama-local"
    assert detail["input_tokens"] == 51
    assert detail["output_tokens"] == 11
    assert detail["execution"]["data_plane"] == "unstructured_knowledge"
    assert detail["execution"]["retrieved_chunks"] >= 1
