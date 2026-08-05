"""Transparent local heuristics and human-governed recommendations."""
import json
import time
import uuid

from fastapi import HTTPException

from app.db import connection, rows


def audit(actor: dict | None, action: str, resource: str, status_code: int, details: dict | None = None) -> None:
    with connection() as conn:
        conn.execute("INSERT INTO audit_log(actor_user_id,actor_email,action,resource,status_code,details_json) VALUES (?,?,?,?,?,?)",
                     ((actor or {}).get("id"), (actor or {}).get("email"), action, resource, status_code, json.dumps(details or {})))


def _record_run(use_case: str, output: str, metadata: dict, latency_ms: float, provider: str = "local") -> str:
    run_id, trace_id = str(uuid.uuid4()), str(uuid.uuid4())
    with connection() as conn:
        conn.execute("""INSERT INTO ai_runs(id,trace_id,use_case,model_provider,model_name,model_version,prompt_name,prompt_version,
          input_tokens,output_tokens,estimated_cost_usd,latency_ms,status,error_type,tools_json,output_text)
          VALUES (?,?,?,?,?,?,?,?,0,0,0,?,'success',NULL,?,?)""",
          (run_id, trace_id, use_case, provider, "transparent-heuristics", "1.0", use_case, "1.0.0",
           latency_ms, json.dumps(metadata), output))
        conn.execute("INSERT INTO evaluations(run_id,metric,score,evaluator,notes) VALUES (?,?,?,?,?)",
                     (run_id, "rule_executed", 1.0, "deterministic-policy-v1", "No ML model; deterministic internal-data rule"))
    return run_id


def generate_recommendations() -> dict:
    started = time.perf_counter()
    candidates: list[dict] = []
    for product in rows("SELECT id,sku,name,stock FROM products WHERE stock<=10 ORDER BY stock"):
        candidates.append({"category": "inventory", "severity": "high" if product["stock"] <= 3 else "medium",
          "title": f"Revisar estoque de {product['sku']}", "rationale": f"Estoque atual de {product['stock']} unidades está no limiar local ≤10.",
          "action": {"type": "review_purchase", "product_id": product["id"]}})
    cash = rows("""SELECT (SELECT COALESCE(SUM(amount),0) FROM accounts_receivable WHERE status IN ('open','overdue')) inflow,
      (SELECT COALESCE(SUM(amount),0) FROM accounts_payable WHERE status IN ('open','overdue')) outflow""")[0]
    if cash["inflow"] - cash["outflow"] < 0:
        candidates.append({"category": "cashflow", "severity": "high", "title": "Revisar caixa projetado negativo",
          "rationale": f"Recebíveis menos obrigações resultam em R$ {cash['inflow']-cash['outflow']:.2f}.",
          "action": {"type": "review_cash_schedule"}})
    opportunity = rows("""SELECT o.id,o.title,o.value,o.probability,c.name customer_name
      FROM opportunities o JOIN customers c ON c.id=o.customer_id
      WHERE o.stage NOT IN ('won','lost') ORDER BY o.value*o.probability DESC LIMIT 1""")
    if opportunity:
        item = opportunity[0]
        candidates.append({"category": "next_best_action", "severity": "medium", "title": f"Avançar {item['title']}",
          "rationale": f"{item['customer_name']} lidera o pipeline ponderado com R$ {item['value']*item['probability']:.2f}.",
          "action": {"type": "create_followup", "opportunity_id": item["id"]}})
    created = 0
    with connection() as conn:
        for item in candidates:
            exists = conn.execute("SELECT 1 FROM recommendations WHERE title=? AND status='pending'", (item["title"],)).fetchone()
            if not exists:
                conn.execute("INSERT INTO recommendations(category,severity,title,rationale,action_json) VALUES (?,?,?,?,?)",
                             (item["category"], item["severity"], item["title"], item["rationale"], json.dumps(item["action"])))
                created += 1
    latency = (time.perf_counter() - started) * 1000
    metadata = {"tools": ["database.inventory.read", "database.finance.read", "database.pipeline.read"],
                "steps": ["read_signals", "apply_threshold_rules", "deduplicate", "queue_for_human"],
                "decision": "human_approval_required", "heuristic": True, "ml_model": False,
                "candidate_count": len(candidates), "created_count": created}
    run_id = _record_run("business_recommendations", f"{len(candidates)} heuristic candidates; {created} queued", metadata, latency)
    return {"run_id": run_id, "created": created, "candidates": len(candidates), "method": "deterministic_heuristics_not_ml"}


def decide_recommendation(recommendation_id: int, decision: str, actor: dict) -> dict:
    if decision not in {"approved", "rejected"}:
        raise HTTPException(422, "Decision must be approved or rejected")
    started = time.perf_counter()
    with connection() as conn:
        current = conn.execute("SELECT * FROM recommendations WHERE id=?", (recommendation_id,)).fetchone()
        if not current:
            raise HTTPException(404, "Recommendation not found")
        if current["status"] != "pending":
            raise HTTPException(409, "Recommendation already decided")
        conn.execute("UPDATE recommendations SET status=?,decided_by=?,decided_at=CURRENT_TIMESTAMP WHERE id=?",
                     (decision, actor["id"], recommendation_id))
    metadata = {"tools": [], "steps": ["human_review", "record_decision"], "decision": decision,
                "recommendation_id": recommendation_id, "human_in_the_loop": True, "business_action_executed": False}
    run_id = _record_run("recommendation_decision", f"Recommendation {recommendation_id} {decision}", metadata,
                         (time.perf_counter() - started) * 1000, provider="human")
    return {"id": recommendation_id, "status": decision, "run_id": run_id,
            "business_action_executed": False}
