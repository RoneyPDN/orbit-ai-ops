"""Deterministic Portuguese intent router and factual business queries.

This module intentionally uses an allowlist of query functions. It never turns
user text into SQL, which keeps the local demo predictable and injection-safe.
"""
from dataclasses import dataclass
import re
import unicodedata

from app.db import rows


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


@dataclass(frozen=True)
class Route:
    intent: str
    sources: list[str]
    decision: str


def detect_route(question: str) -> Route:
    q = normalize(question)
    diagnosis_terms = ("diagnostico executivo", "diagnostico da empresa", "analise executiva", "visao executiva", "panorama executivo")
    requested_domains = sum(any(term in q for term in group) for group in (
        ("receita", "faturamento", "vendas"), ("pipeline", "oportunidade", "funil"),
        ("estoque", "ruptura", "inventario"), ("risco", "alerta"), ("caixa", "pagar", "receber", "financeiro")))
    if any(term in q for term in diagnosis_terms) or (requested_domains >= 3 and any(term in q for term in ("empresa", "executivo", "diagnostico", "panorama"))):
        return Route("executive_diagnosis",
                     ["orders", "opportunities", "products", "accounts_payable", "accounts_receivable"],
                     "multi_domain_executive_query")
    # More specific concepts precede broad product/order terms.
    if any(term in q for term in ("estoque", "ruptura", "sem estoque", "baixo estoque")):
        return Route("stock_status", ["products"], "inventory_query")
    if any(term in q for term in ("receita", "faturamento", "vendeu", "vendas", "ticket medio")):
        return Route("revenue_summary", ["orders", "order_items", "customers"], "financial_query")
    if any(term in q for term in ("oportunidade", "pipeline", "funil", "proposta")):
        return Route("opportunity_pipeline", ["opportunities", "customers"], "crm_pipeline_query")
    if any(term in q for term in ("pedido", "compras", "encomenda")):
        return Route("orders_summary", ["orders", "order_items", "customers"], "orders_query")
    if any(term in q for term in ("produto", "catalogo", "sku", "preco")):
        return Route("product_catalog", ["products"], "catalog_query")
    if any(term in q for term in ("cliente", "conta", "segmento")):
        return Route("customer_summary", ["customers"], "crm_customer_query")
    if any(term in q for term in ("resumo", "panorama", "situacao", "empresa", "operacao", "indicadores")):
        return Route("business_overview", ["customers", "opportunities", "products", "orders"], "overview_query")
    return Route("unsupported", [], "no_supported_intent")


def _mentioned_entity(question: str, table: str, fields: tuple[str, ...]) -> dict | None:
    q = normalize(question)
    candidates = rows(f"SELECT * FROM {table}")
    matches: list[tuple[int, dict]] = []
    for item in candidates:
        for field in fields:
            value = normalize(str(item.get(field, "")))
            if value and value in q:
                matches.append((len(value), item))
    return max(matches, default=(0, None), key=lambda pair: pair[0])[1]


def answer_question(question: str) -> dict:
    route = detect_route(question)
    q = normalize(question)
    entities: list[dict] = []

    routes_consulted: list[str] = []

    if route.intent == "executive_diagnosis":
        routes_consulted = ["revenue_summary", "opportunity_pipeline", "stock_status", "cashflow_risk"]
        business = rows("""SELECT
          (SELECT COUNT(*) FROM customers) customers,
          (SELECT COUNT(*) FROM orders) orders,
          (SELECT COALESCE(SUM(total),0) FROM orders) revenue,
          (SELECT COUNT(*) FROM opportunities WHERE stage NOT IN ('won','lost')) open_opportunities,
          (SELECT COALESCE(SUM(value),0) FROM opportunities WHERE stage NOT IN ('won','lost')) pipeline,
          (SELECT COALESCE(SUM(value*probability),0) FROM opportunities WHERE stage NOT IN ('won','lost')) weighted_pipeline,
          (SELECT COALESCE(SUM(stock),0) FROM products) stock_units""")[0]
        low_stock = rows("SELECT sku,name,stock FROM products WHERE stock<=10 ORDER BY stock,sku")
        finance = rows("""SELECT
          (SELECT COALESCE(SUM(amount),0) FROM accounts_receivable WHERE status IN ('open','overdue')) receivable,
          (SELECT COALESCE(SUM(amount),0) FROM accounts_payable WHERE status IN ('open','overdue')) payable,
          (SELECT COUNT(*) FROM accounts_receivable WHERE status='overdue') overdue_receivable,
          (SELECT COUNT(*) FROM accounts_payable WHERE status='overdue') overdue_payable""")[0]
        risks: list[str] = []
        if low_stock:
            risks.append("estoque baixo: " + ", ".join(f"{x['sku']} ({x['stock']})" for x in low_stock))
        projected_cash = finance["receivable"] - finance["payable"]
        if projected_cash < 0:
            risks.append(f"saldo de caixa projetado negativo em R$ {abs(projected_cash):.2f}")
        if finance["overdue_receivable"] or finance["overdue_payable"]:
            risks.append(f"títulos vencidos: {finance['overdue_receivable']} a receber e {finance['overdue_payable']} a pagar")
        if not risks:
            risks.append("nenhum risco crítico pelas regras locais atuais")
        answer = ("DIAGNÓSTICO EXECUTIVO FUNDAMENTADO\n"
                  f"Receita: R$ {business['revenue']:.2f} em {business['orders']} pedido(s).\n"
                  f"Pipeline: {business['open_opportunities']} oportunidade(s), R$ {business['pipeline']:.2f} total e "
                  f"R$ {business['weighted_pipeline']:.2f} ponderado.\n"
                  f"Estoque: {business['stock_units']} unidade(s) totais; "
                  f"{len(low_stock)} SKU(s) no limiar baixo (≤10).\n"
                  f"Caixa: R$ {finance['receivable']:.2f} a receber, R$ {finance['payable']:.2f} a pagar, "
                  f"saldo projetado de R$ {projected_cash:.2f}.\n"
                  "Riscos detectados: " + "; ".join(risks) + ".")

    elif route.intent == "customer_summary":
        customer = _mentioned_entity(question, "customers", ("name", "email"))
        if customer:
            entities.append({"type": "customer", "id": customer["id"], "name": customer["name"]})
            opp = rows("SELECT COUNT(*) count,COALESCE(SUM(value),0) value FROM opportunities WHERE customer_id=?", (customer["id"],))[0]
            orders = rows("SELECT COUNT(*) count,COALESCE(SUM(total),0) revenue FROM orders WHERE customer_id=?", (customer["id"],))[0]
            answer = (f"{customer['name']} é cliente do segmento {customer['segment']} ({customer['email']}). "
                      f"Possui {opp['count']} oportunidade(s), R$ {opp['value']:.2f} em pipeline, "
                      f"e {orders['count']} pedido(s), somando R$ {orders['revenue']:.2f}.")
        else:
            data = rows("SELECT segment,COUNT(*) count FROM customers GROUP BY segment ORDER BY count DESC,segment")
            total = sum(item["count"] for item in data)
            breakdown = ", ".join(f"{item['segment']}: {item['count']}" for item in data)
            answer = f"Há {total} cliente(s). Distribuição por segmento — {breakdown or 'sem dados'}."

    elif route.intent == "opportunity_pipeline":
        customer = _mentioned_entity(question, "customers", ("name", "email"))
        params, where = ((customer["id"],), " WHERE o.customer_id=?") if customer else ((), "")
        data = rows(f"""SELECT o.stage,COUNT(*) count,COALESCE(SUM(o.value),0) value,
          COALESCE(SUM(o.value*o.probability),0) weighted FROM opportunities o{where}
          GROUP BY o.stage ORDER BY value DESC""", params)
        if customer:
            entities.append({"type": "customer", "id": customer["id"], "name": customer["name"]})
        total, weighted = sum(x["value"] for x in data), sum(x["weighted"] for x in data)
        stages = "; ".join(f"{x['stage']}: {x['count']} / R$ {x['value']:.2f}" for x in data)
        scope = f" de {customer['name']}" if customer else ""
        answer = f"Pipeline{scope}: R$ {total:.2f} total e R$ {weighted:.2f} ponderado. {stages or 'Sem oportunidades.'}"

    elif route.intent == "product_catalog":
        product = _mentioned_entity(question, "products", ("name", "sku"))
        if product:
            entities.append({"type": "product", "id": product["id"], "sku": product["sku"]})
            answer = f"{product['name']} ({product['sku']}): preço R$ {product['price']:.2f} e {product['stock']} unidade(s) em estoque."
        else:
            data = rows("SELECT sku,name,price,stock FROM products ORDER BY name")
            answer = "Catálogo: " + "; ".join(f"{x['name']} ({x['sku']}) — R$ {x['price']:.2f}, estoque {x['stock']}" for x in data)

    elif route.intent == "stock_status":
        product = _mentioned_entity(question, "products", ("name", "sku"))
        if product:
            entities.append({"type": "product", "id": product["id"], "sku": product["sku"]})
            answer = f"{product['name']} ({product['sku']}) tem {product['stock']} unidade(s) em estoque."
        else:
            data = rows("SELECT sku,name,stock FROM products ORDER BY stock,sku")
            low = [x for x in data if x["stock"] <= 10]
            answer = (f"Estoque total: {sum(x['stock'] for x in data)} unidade(s) em {len(data)} produto(s). "
                      + ("Atenção: " + "; ".join(f"{x['sku']} com {x['stock']}" for x in low) if low else "Nenhum SKU com estoque baixo (≤10)."))

    elif route.intent == "orders_summary":
        customer = _mentioned_entity(question, "customers", ("name", "email"))
        if customer:
            entities.append({"type": "customer", "id": customer["id"], "name": customer["name"]})
            data = rows("SELECT COUNT(*) count,COALESCE(SUM(total),0) total,COALESCE(AVG(total),0) average FROM orders WHERE customer_id=?", (customer["id"],))[0]
            scope = f" de {customer['name']}"
        else:
            data = rows("SELECT COUNT(*) count,COALESCE(SUM(total),0) total,COALESCE(AVG(total),0) average FROM orders")[0]
            scope = ""
        answer = f"Pedidos{scope}: {data['count']} registro(s), total de R$ {data['total']:.2f} e ticket médio de R$ {data['average']:.2f}."

    elif route.intent == "revenue_summary":
        customer = _mentioned_entity(question, "customers", ("name", "email"))
        product = _mentioned_entity(question, "products", ("name", "sku"))
        if product:
            entities.append({"type": "product", "id": product["id"], "sku": product["sku"]})
            data = rows("SELECT COALESCE(SUM(quantity*unit_price),0) revenue,COALESCE(SUM(quantity),0) units FROM order_items WHERE product_id=?", (product["id"],))[0]
            answer = f"Receita de {product['name']} ({product['sku']}): R$ {data['revenue']:.2f}, com {data['units']} unidade(s) vendida(s)."
        elif customer:
            entities.append({"type": "customer", "id": customer["id"], "name": customer["name"]})
            data = rows("SELECT COALESCE(SUM(total),0) revenue,COUNT(*) orders FROM orders WHERE customer_id=?", (customer["id"],))[0]
            answer = f"Receita de {customer['name']}: R$ {data['revenue']:.2f} em {data['orders']} pedido(s)."
        else:
            data = rows("SELECT COALESCE(SUM(total),0) revenue,COUNT(*) orders,COALESCE(AVG(total),0) average FROM orders")[0]
            answer = f"Receita registrada: R$ {data['revenue']:.2f} em {data['orders']} pedido(s); ticket médio de R$ {data['average']:.2f}."

    elif route.intent == "business_overview":
        data = rows("""SELECT (SELECT COUNT(*) FROM customers) customers,
          (SELECT COUNT(*) FROM opportunities) opportunities,
          (SELECT COALESCE(SUM(value),0) FROM opportunities) pipeline,
          (SELECT COUNT(*) FROM orders) orders,(SELECT COALESCE(SUM(total),0) FROM orders) revenue,
          (SELECT COALESCE(SUM(stock),0) FROM products) stock""")[0]
        answer = (f"Visão da empresa: {data['customers']} clientes, {data['opportunities']} oportunidade(s) "
                  f"com pipeline de R$ {data['pipeline']:.2f}, {data['orders']} pedido(s), receita de "
                  f"R$ {data['revenue']:.2f} e {data['stock']} unidade(s) em estoque.")

    else:
        answer = ("Ainda não reconheço essa pergunta. Posso consultar clientes, oportunidades/pipeline, "
                  "produtos/preços, pedidos, receita e estoque. Tente, por exemplo: “Qual é o estoque do AI Scale?”")

    result = {"answer": answer, "intent": route.intent, "route": route.decision,
            "sources": route.sources, "entities": entities,
            "decision": "answered_from_local_data" if route.intent != "unsupported" else "clarification_requested"}
    if routes_consulted:
        result["routes_consulted"] = routes_consulted
    return result
