"""Local persistent RAG: safe ingestion, hashing embeddings and cited retrieval."""
from hashlib import blake2b, sha256
import json
import math
from pathlib import Path
import re

from fastapi import HTTPException

from app.db import connection, rows


EMBEDDING_VERSION = "hashing-vector-v1-256"
INDEX_VERSION = "orbit-knowledge-v1"
DIMENSIONS = 256
KNOWLEDGE_ROOT = Path("data/knowledge")
ALLOWED_SUFFIXES = {".txt", ".md"}
MAX_FILE_BYTES = 500_000


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-zà-ÿ0-9_-]+", text.lower())


def embed(text: str) -> list[float]:
    """Deterministic feature-hashing embedding; transparent fallback, not an ML model."""
    vector = [0.0] * DIMENSIONS
    for token in _tokens(text):
        digest = blake2b(token.encode(), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "big") % DIMENSIONS
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def chunk_text(text: str, size: int = 120, overlap: int = 20) -> list[str]:
    words = text.split()
    if not words:
        return []
    step = size - overlap
    return [" ".join(words[start:start + size]) for start in range(0, len(words), step) if words[start:start + size]]


def read_safe_file(file_path: str) -> tuple[str, str]:
    root = KNOWLEDGE_ROOT.resolve()
    candidate = (root / file_path).resolve()
    if root not in candidate.parents or candidate.suffix.lower() not in ALLOWED_SUFFIXES:
        raise HTTPException(400, "File must be a .txt or .md inside data/knowledge")
    if not candidate.is_file() or candidate.stat().st_size > MAX_FILE_BYTES:
        raise HTTPException(400, "Knowledge file missing or exceeds 500 KB")
    return candidate.read_text(encoding="utf-8"), candidate.name


def ingest_document(title: str, content: str | None, file_path: str | None, access_role: str, user_id: int) -> dict:
    if bool(content) == bool(file_path):
        raise HTTPException(422, "Provide exactly one of content or file_path")
    source_type, source_name = "text", "inline"
    if file_path:
        content, source_name = read_safe_file(file_path)
        source_type = "file"
    assert content is not None
    chunks = chunk_text(content)
    if not chunks:
        raise HTTPException(422, "Document has no indexable content")
    digest = sha256(content.encode()).hexdigest()
    with connection() as conn:
        existing = conn.execute("SELECT * FROM knowledge_documents WHERE content_sha256=?", (digest,)).fetchone()
        if existing:
            return {"id": existing["id"], "title": existing["title"], "chunk_count": existing["chunk_count"], "deduplicated": True}
        cur = conn.execute("INSERT INTO knowledge_documents(title,source_name,source_type,access_role,content_sha256,chunk_count,created_by) VALUES (?,?,?,?,?,?,?)",
                           (title, source_name, source_type, access_role, digest, len(chunks), user_id))
        document_id = cur.lastrowid
        for index, chunk in enumerate(chunks):
            conn.execute("INSERT INTO knowledge_chunks(document_id,chunk_index,content,embedding_json,embedding_version,index_version) VALUES (?,?,?,?,?,?)",
                         (document_id, index, chunk, json.dumps(embed(chunk)), EMBEDDING_VERSION, INDEX_VERSION))
    return {"id": document_id, "title": title, "chunk_count": len(chunks), "deduplicated": False,
            "embedding_version": EMBEDDING_VERSION, "index_version": INDEX_VERSION}


def _similarity(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right))


def retrieve(question: str, role: str, limit: int = 4) -> list[dict]:
    query = embed(question)
    allowed = ("all", role)
    candidates = rows("""SELECT c.id,c.chunk_index,c.content,c.embedding_json,c.embedding_version,c.index_version,
      d.id document_id,d.title,d.source_name FROM knowledge_chunks c JOIN knowledge_documents d ON d.id=c.document_id
      WHERE d.access_role IN (?,?)""", allowed)
    ranked = sorted(candidates, key=lambda item: _similarity(query, json.loads(item["embedding_json"])), reverse=True)
    return [{key: item[key] for key in ("id", "chunk_index", "content", "embedding_version", "index_version", "document_id", "title", "source_name")}
            | {"score": round(_similarity(query, json.loads(item["embedding_json"])), 6)} for item in ranked[:limit] if item and _similarity(query, json.loads(item["embedding_json"])) > 0]


def is_knowledge_question(question: str) -> bool:
    q = question.lower()
    return any(term in q for term in ("política", "politica", "procedimento", "manual", "documento", "contrato", "garantia", "devolução", "devolucao", "onboarding", "compliance"))


def answer_knowledge(question: str, role: str) -> dict:
    chunks = retrieve(question, role)
    if not chunks:
        answer = "Não encontrei conteúdo autorizado relevante na base de conhecimento local."
    else:
        answer = "\n\n".join(f"{item['content']} [Fonte: {item['title']} · trecho {item['chunk_index'] + 1}]" for item in chunks)
    citations = [{"document_id": item["document_id"], "title": item["title"], "source_name": item["source_name"],
                  "chunk_id": item["id"], "chunk_index": item["chunk_index"], "score": item["score"]} for item in chunks]
    return {"answer": answer, "intent": "knowledge_rag", "route": "local_vector_retrieval",
            "sources": ["knowledge_documents", "knowledge_chunks"], "entities": citations,
            "decision": "answered_from_authorized_knowledge" if chunks else "no_relevant_authorized_chunks",
            "citations": citations, "embedding_version": EMBEDDING_VERSION, "index_version": INDEX_VERSION}


def status() -> dict:
    stats = rows("SELECT COUNT(*) documents,COALESCE(SUM(chunk_count),0) chunks FROM knowledge_documents")[0]
    return {**stats, "vector_store": "sqlite-persistent-cosine", "embedding_provider": "local-feature-hashing",
            "embedding_version": EMBEDDING_VERSION, "index_version": INDEX_VERSION,
            "semantic_embedding_model_available": False,
            "message": "No Ollama embedding model installed; transparent deterministic hashing fallback active"}
