import json
import time
import uuid
from datetime import date, timedelta

from fastapi import HTTPException

from app.config import settings
from app.db import connection, rows
from app.models import OrderIn, PurchaseIn
from app.copilot import answer_question
from app.providers import LocalProviderError, OllamaLocalProvider
from app.rag import answer_knowledge, is_knowledge_question


def create_order(payload: OrderIn) -> dict:
    with connection() as conn:
        if not conn.execute("SELECT 1 FROM customers WHERE id=?", (payload.customer_id,)).fetchone():
            raise HTTPException(404, "Customer not found")
        prepared, total = [], 0.0
        for item in payload.items:
            product = conn.execute("SELECT * FROM products WHERE id=?", (item.product_id,)).fetchone()
            if not product:
                raise HTTPException(404, f"Product {item.product_id} not found")
            if product["stock"] < item.quantity:
                raise HTTPException(409, f"Insufficient stock for {product['sku']}")
            prepared.append((product, item.quantity))
            total += product["price"] * item.quantity
        cur = conn.execute("INSERT INTO orders(customer_id,total) VALUES (?,?)", (payload.customer_id, total))
        order_id = cur.lastrowid
        for product, quantity in prepared:
            conn.execute("INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES (?,?,?,?)",
                         (order_id, product["id"], quantity, product["price"]))
            conn.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product["id"]))
        conn.execute("INSERT INTO accounts_receivable(customer_id,order_id,description,amount,due_date) VALUES (?,?,?,?,?)",
                     (payload.customer_id, order_id, f"Pedido de venda #{order_id}", total, (date.today() + timedelta(days=30)).isoformat()))
    return {"id": order_id, "customer_id": payload.customer_id, "total": round(total, 2), "status": "confirmed"}


def create_purchase(payload: PurchaseIn) -> dict:
    with connection() as conn:
        supplier = conn.execute("SELECT * FROM suppliers WHERE id=? AND status='active'", (payload.supplier_id,)).fetchone()
        if not supplier:
            raise HTTPException(404, "Active supplier not found")
        prepared, total = [], 0.0
        for item in payload.items:
            product = conn.execute("SELECT * FROM products WHERE id=?", (item.product_id,)).fetchone()
            if not product:
                raise HTTPException(404, f"Product {item.product_id} not found")
            prepared.append(item)
            total += item.quantity * item.unit_cost
        cur = conn.execute("INSERT INTO purchase_orders(supplier_id,status,total) VALUES (?,'received',?)", (payload.supplier_id, total))
        purchase_id = cur.lastrowid
        for item in prepared:
            conn.execute("INSERT INTO purchase_order_items(purchase_order_id,product_id,quantity,unit_cost) VALUES (?,?,?,?)",
                         (purchase_id, item.product_id, item.quantity, item.unit_cost))
            conn.execute("UPDATE products SET stock=stock+? WHERE id=?", (item.quantity, item.product_id))
        payable = conn.execute("INSERT INTO accounts_payable(supplier_id,purchase_order_id,description,amount,due_date) VALUES (?,?,?,?,?)",
                               (payload.supplier_id, purchase_id, f"Pedido de compra #{purchase_id}", total, payload.due_date))
    return {"id": purchase_id, "supplier_id": payload.supplier_id, "status": "received",
            "total": round(total, 2), "payable_id": payable.lastrowid}


def financial_overview() -> dict:
    payable = rows("""SELECT COALESCE(SUM(CASE WHEN status IN ('open','overdue') THEN amount ELSE 0 END),0) open_amount,
      COALESCE(SUM(CASE WHEN status='paid' THEN amount ELSE 0 END),0) paid_amount,COUNT(*) count FROM accounts_payable""")[0]
    receivable = rows("""SELECT COALESCE(SUM(CASE WHEN status IN ('open','overdue') THEN amount ELSE 0 END),0) open_amount,
      COALESCE(SUM(CASE WHEN status='received' THEN amount ELSE 0 END),0) received_amount,COUNT(*) count FROM accounts_receivable""")[0]
    projected = receivable["open_amount"] - payable["open_amount"]
    realized = receivable["received_amount"] - payable["paid_amount"]
    timeline = rows("""SELECT due_date date,'inflow' type,amount,status,description FROM accounts_receivable
      UNION ALL SELECT due_date date,'outflow' type,amount,status,description FROM accounts_payable ORDER BY date LIMIT 30""")
    return {"accounts_payable": payable, "accounts_receivable": receivable,
            "projected_balance": round(projected, 2), "realized_balance": round(realized, 2), "timeline": timeline,
            "source": "native_internal_ledger"}


def run_local_ai(question: str, force_failure: bool = False, provider_mode: str = "deterministic", role: str = "operations") -> dict:
    run_id, trace_id = str(uuid.uuid4()), str(uuid.uuid4())
    started = time.perf_counter()
    input_tokens, output_tokens = 0, 0
    tools, status, error, output, result = [], "success", None, None, None
    model_provider, model_name, model_version = "local", "deterministic-demo", "1.0"
    prompt_name, prompt_version = "executive-copilot-router", "2.0.0"
    try:
        if force_failure:
            raise RuntimeError("Simulated provider failure")
        result = answer_knowledge(question, role) if is_knowledge_question(question) else answer_question(question)
        output = result["answer"]
        tools = [f"database.{source}.read" for source in result["sources"]]
        if provider_mode == "local_llm":
            provider = OllamaLocalProvider()
            model_provider, model_name, model_version = "ollama-local", provider.model, "configured-local"
            prompt_name, prompt_version = "grounded-business-answer", "1.0.0"
            citation_rule = " Preserve as citações [Fonte: ...] na resposta." if result["intent"] == "knowledge_rag" else ""
            prompt = ("Você é o copiloto empresarial Orbit. Responda em português usando SOMENTE os fatos fornecidos, "
                      "sem inventar valores. Seja conciso." + citation_rule + "\n\nPergunta: " + question + "\nFatos verificados: " + output)
            generated = provider.generate(prompt)
            output = generated.text
            input_tokens, output_tokens = generated.input_tokens, generated.output_tokens
            model_provider, model_name, model_version = "ollama-local", generated.model_name, generated.model_version
    except Exception as exc:
        status, error = "failure", type(exc).__name__
    latency = (time.perf_counter() - started) * 1000
    if provider_mode == "deterministic":
        output_tokens = 0
    cost = 0.0
    execution = {"tools": tools, "steps": ["normalize", "route_intent", "query_allowlist", "format_answer"] if result else [],
                 "intent": (result or {}).get("intent"), "route": (result or {}).get("route"),
                 "sources": (result or {}).get("sources", []), "entities": (result or {}).get("entities", []),
                 "decision": (result or {}).get("decision")}
    if provider_mode == "local_llm":
        execution.update({"provider_mode": provider_mode, "grounding": "deterministic_database_answer"})
    if result and result.get("routes_consulted"):
        execution["routes_consulted"] = result["routes_consulted"]
    if result and result.get("citations") is not None:
        execution.update({"citations": result["citations"], "retrieved_chunks": len(result["citations"]),
                          "embedding_version": result["embedding_version"], "index_version": result["index_version"],
                          "data_plane": "unstructured_knowledge"})
    with connection() as conn:
        conn.execute("""INSERT INTO ai_runs(id,trace_id,use_case,model_provider,model_name,model_version,prompt_name,prompt_version,
          input_tokens,output_tokens,estimated_cost_usd,latency_ms,status,error_type,tools_json,output_text)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (run_id, trace_id, "executive_summary", model_provider, model_name, model_version,
          prompt_name, prompt_version, input_tokens, output_tokens, cost, latency, status, error, json.dumps(execution), output))
        if status == "success":
            metric = "retrieval_has_citations" if result["intent"] == "knowledge_rag" else "route_supported"
            score = float(bool(result.get("citations"))) if result["intent"] == "knowledge_rag" else float(result["intent"] != "unsupported")
            conn.execute("INSERT INTO evaluations(run_id,metric,score,evaluator,notes) VALUES (?,?,?,?,?)",
                         (run_id, metric, score, "local-rag-v1" if result["intent"] == "knowledge_rag" else "deterministic-router-v2", f"intent={result['intent']}; sources={','.join(result['sources'])}"))
    if status == "failure":
        raise HTTPException(503, detail={"message": "AI run failed; deterministic mode remains available", "run_id": run_id, "trace_id": trace_id, "error_type": error})
    return {"run_id": run_id, "trace_id": trace_id, "answer": output,
            "interpretation": {key: result[key] for key in ("intent", "route", "sources", "entities", "decision", "routes_consulted") if key in result},
            "telemetry": {"provider": model_provider, "model": model_name, "latency_ms": round(latency, 2), "input_tokens": input_tokens, "output_tokens": output_tokens, "estimated_cost_usd": cost, "local_compute_cost_not_measured": provider_mode == "local_llm", "tools": tools}}


def observability_summary() -> dict:
    summary = rows("""SELECT COUNT(*) runs, COALESCE(SUM(estimated_cost_usd),0) cost_usd,
      COALESCE(AVG(latency_ms),0) avg_latency_ms, COALESCE(SUM(status='failure'),0) failures,
      COALESCE(SUM(input_tokens+output_tokens),0) tokens FROM ai_runs""")[0]
    summary["budget_usd"] = settings.monthly_ai_budget_usd
    summary["budget_used_pct"] = round(summary["cost_usd"] / settings.monthly_ai_budget_usd * 100, 4)
    summary["alert"] = summary["budget_used_pct"] >= 80
    summary["avg_latency_ms"] = round(summary["avg_latency_ms"], 2)
    return summary
