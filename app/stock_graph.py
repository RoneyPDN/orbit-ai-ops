"""Small, isolated LangGraph showcase for inventory risk decisions.

The rest of Orbit does not depend on this graph. Nodes deliberately use local,
deterministic logic so the workflow is reproducible and credential-free.
"""
from typing import Literal, TypedDict
import json
import time
import uuid

from fastapi import HTTPException
from langgraph.graph import END, START, StateGraph

from app.db import connection


class StockRiskState(TypedDict, total=False):
    product_id: int
    sku: str
    product_name: str
    current_stock: int
    units_sold: int
    demand_signal: float
    risk: Literal["high", "medium", "low"]
    recommendation: str
    tools: list[str]


def load_inventory_context(state: StockRiskState) -> StockRiskState:
    """Tool node: combines inventory with recorded order-item demand."""
    with connection() as conn:
        row = conn.execute("""SELECT p.id,p.sku,p.name,p.stock,COALESCE(SUM(oi.quantity),0) units_sold
          FROM products p LEFT JOIN order_items oi ON oi.product_id=p.id
          WHERE p.id=? GROUP BY p.id""", (state["product_id"],)).fetchone()
    if not row:
        raise HTTPException(404, "Product not found")
    sold = int(row["units_sold"])
    return {**state, "sku": row["sku"], "product_name": row["name"],
            "current_stock": row["stock"], "units_sold": sold,
            "demand_signal": max(1.0, sold / 4), "tools": ["inventory.read", "sales.aggregate"]}


def assess_risk(state: StockRiskState) -> StockRiskState:
    coverage = state["current_stock"] / state["demand_signal"]
    risk: Literal["high", "medium", "low"] = "high" if coverage < 2 else "medium" if coverage < 5 else "low"
    return {**state, "risk": risk}


def route_risk(state: StockRiskState) -> Literal["recommend", "healthy"]:
    return "healthy" if state["risk"] == "low" else "recommend"


def recommend_restock(state: StockRiskState) -> StockRiskState:
    target = max(10, round(state["demand_signal"] * 8))
    amount = max(0, target - state["current_stock"])
    return {**state, "recommendation": f"Repor {amount} unidades de {state['sku']} para cobertura-alvo de 8 ciclos."}


def mark_healthy(state: StockRiskState) -> StockRiskState:
    return {**state, "recommendation": f"Estoque de {state['sku']} saudável; manter monitoramento."}


builder = StateGraph(StockRiskState)
builder.add_node("load_context", load_inventory_context)
builder.add_node("assess_risk", assess_risk)
builder.add_node("recommend", recommend_restock)
builder.add_node("healthy", mark_healthy)
builder.add_edge(START, "load_context")
builder.add_edge("load_context", "assess_risk")
builder.add_conditional_edges("assess_risk", route_risk, {"recommend": "recommend", "healthy": "healthy"})
builder.add_edge("recommend", END)
builder.add_edge("healthy", END)
stock_risk_graph = builder.compile()


def analyze_stock_risk(product_id: int) -> dict:
    run_id, trace_id, started = str(uuid.uuid4()), str(uuid.uuid4()), time.perf_counter()
    status, error, result = "success", None, None
    try:
        result = stock_risk_graph.invoke({"product_id": product_id, "tools": []})
    except HTTPException:
        raise
    except Exception as exc:
        status, error = "failure", type(exc).__name__
    latency = (time.perf_counter() - started) * 1000
    output = result["recommendation"] if result else None
    input_tokens = 0
    output_tokens = 0  # no LLM call in this deterministic graph
    with connection() as conn:
        conn.execute("""INSERT INTO ai_runs(id,trace_id,use_case,model_provider,model_name,model_version,prompt_name,prompt_version,
          input_tokens,output_tokens,estimated_cost_usd,latency_ms,status,error_type,tools_json,output_text)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (run_id, trace_id, "stock_risk_graph", "local", "rules-engine", "1.0",
          "stock-risk-policy", "1.0.0", input_tokens, output_tokens, 0.0, latency, status, error,
          json.dumps({"tools": (result or {}).get("tools", []),
                      "steps": ["load_context", "assess_risk", route_risk(result)] if result else [],
                      "decision": (result or {}).get("risk")}), output))
        if status == "success":
            conn.execute("INSERT INTO evaluations(run_id,metric,score,evaluator,notes) VALUES (?,?,?,?,?)",
                         (run_id, "recommendation_present", float(bool(output)), "rule-based-v1", f"risk={result['risk']}"))
    if not result:
        raise HTTPException(500, detail={"message": "Graph execution failed", "run_id": run_id})
    return {"run_id": run_id, "trace_id": trace_id, "graph": "stock-risk-v1", "result": result,
            "telemetry": {"latency_ms": round(latency, 2), "cost_usd": 0.0, "tokens": 0, "nodes": ["load_context", "assess_risk", route_risk(result)]}}
