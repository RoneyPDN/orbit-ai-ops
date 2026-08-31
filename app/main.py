from contextlib import asynccontextmanager
import json
import sqlite3

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.db import connection, init_db, rows
from app.models import AIRequest, ContactIn, CustomerIn, FeedbackIn, FollowupIn, InteractionIn, KnowledgeDocumentIn, LoginIn, NoteIn, OpportunityIn, OrderIn, PayableIn, ProductIn, PurchaseIn, ReceivableIn, SupplierIn
from app.auth import current_user, login, logout, require_roles
from app.governance import audit, decide_recommendation, generate_recommendations
from app.seed import seed
from app.services import create_order, create_purchase, financial_overview, observability_summary, run_local_ai
from app.integrations.contracts import NoExternalAdapter
from app.providers import OllamaLocalProvider
from app.rag import ingest_document, status as rag_status
from app.stock_graph import analyze_stock_risk
from app.evaluations import run_copilot_evaluation


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db(); seed()
    yield


app = FastAPI(title="Orbit AI Ops", version="0.1.0", lifespan=lifespan,
              description="AI-native business platform with built-in LLMOps")


@app.middleware("http")
async def protect_dashboard(request: Request, call_next):
    public = request.url.path in {"/login", "/api/auth/login", "/health", "/ready"}
    user = current_user(request.cookies.get("orbit_session"))
    request.state.user = user
    if not public and not user:
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "Authentication required"}, status_code=401)
        return RedirectResponse("/login", status_code=303)
    response = await call_next(request)
    if user and request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path.startswith("/api/") and not request.url.path.startswith("/api/auth/"):
        audit(user, request.method, request.url.path, response.status_code)
    return response


@app.get("/login", response_class=HTMLResponse)
def login_page():
    from app.ui import LOGIN_PAGE
    return LOGIN_PAGE


@app.post("/api/auth/login")
def auth_login(body: LoginIn, response: Response):
    result = login(body.email, body.password)
    if not result:
        raise HTTPException(401, "Invalid credentials")
    token, user = result
    response.set_cookie("orbit_session", token, httponly=True, samesite="strict", max_age=28800)
    return {"user": user}


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response):
    logout(request.cookies.get("orbit_session"))
    response.delete_cookie("orbit_session")
    return {"ok": True}


@app.get("/api/auth/me")
def auth_me(request: Request): return current_user(request.cookies.get("orbit_session"))


def insert(table: str, data: dict) -> dict:
    try:
        with connection() as conn:
            keys = list(data)
            cur = conn.execute(f"INSERT INTO {table}({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})", tuple(data.values()))
            row = conn.execute(f"SELECT * FROM {table} WHERE id=?", (cur.lastrowid,)).fetchone()
            return dict(row)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/health")
def health(): return {"status": "ok", "version": app.version}


@app.get("/api/customers")
def customers(): return rows("SELECT * FROM customers ORDER BY id")


@app.post("/api/customers", status_code=201)
def add_customer(body: CustomerIn): return insert("customers", body.model_dump())


@app.get("/api/opportunities")
def opportunities(): return rows("SELECT o.*,c.name customer_name FROM opportunities o JOIN customers c ON c.id=o.customer_id ORDER BY o.id")


@app.post("/api/opportunities", status_code=201)
def add_opportunity(body: OpportunityIn): return insert("opportunities", body.model_dump())


@app.get("/api/products")
def products(): return rows("SELECT * FROM products ORDER BY id")


@app.post("/api/products", status_code=201)
def add_product(body: ProductIn): return insert("products", body.model_dump())


@app.get("/api/orders")
def orders(): return rows("SELECT o.*,c.name customer_name FROM orders o JOIN customers c ON c.id=o.customer_id ORDER BY o.id DESC")


@app.post("/api/orders", status_code=201)
def add_order(body: OrderIn): return create_order(body)


@app.post("/api/ai/run")
def ai_run(body: AIRequest, request: Request): return run_local_ai(body.question, body.force_failure, body.provider, request.state.user["role"])


@app.get("/api/ai/provider/status")
def ai_provider_status(): return OllamaLocalProvider().status()


@app.get("/api/knowledge/status")
def knowledge_status(): return rag_status()


@app.get("/api/knowledge/documents")
def knowledge_documents(request: Request):
    role = request.state.user["role"]
    return rows("SELECT id,title,source_name,source_type,access_role,chunk_count,created_at FROM knowledge_documents WHERE access_role IN ('all',?) ORDER BY created_at DESC", (role,))


@app.post("/api/knowledge/documents", status_code=201)
def add_knowledge_document(body: KnowledgeDocumentIn, request: Request,
                           _: dict = Depends(require_roles("admin"))):
    return ingest_document(body.title, body.content, body.file_path, body.access_role, request.state.user["id"])


@app.post("/api/ai/stock-risk/{product_id}")
def stock_risk(product_id: int): return analyze_stock_risk(product_id)


@app.get("/api/evaluations/copilot")
def copilot_evaluation(): return run_copilot_evaluation()


@app.get("/api/llmops/runs")
def ai_runs(): return rows("SELECT * FROM ai_runs ORDER BY created_at DESC LIMIT 100")


@app.get("/api/llmops/runs/{run_id}")
def run_detail(run_id: str):
    found = rows("SELECT * FROM ai_runs WHERE id=?", (run_id,))
    if not found:
        raise HTTPException(404, "Run not found")
    run = found[0]
    raw = json.loads(run.pop("tools_json"))
    run["execution"] = raw if isinstance(raw, dict) else {"tools": raw, "steps": [], "decision": None}
    run["evaluations"] = rows("SELECT metric,score,evaluator,notes,created_at FROM evaluations WHERE run_id=?", (run_id,))
    run["feedback"] = rows("SELECT rating,comment,created_at FROM feedback WHERE run_id=?", (run_id,))
    return run


@app.get("/api/llmops/summary")
def llmops_summary(): return observability_summary()


@app.get("/api/llmops/prompts")
def prompts(): return rows("SELECT * FROM prompt_versions ORDER BY name,version DESC")


@app.post("/api/llmops/feedback", status_code=201)
def feedback(body: FeedbackIn): return insert("feedback", body.model_dump())


@app.get("/api/relationships")
def relationships():
    return {
      "contacts": rows("SELECT x.*,c.name customer_name FROM contacts x JOIN customers c ON c.id=x.customer_id ORDER BY x.id"),
      "interactions": rows("SELECT i.*,c.name customer_name,x.name contact_name FROM interactions i JOIN customers c ON c.id=i.customer_id LEFT JOIN contacts x ON x.id=i.contact_id ORDER BY i.occurred_at DESC"),
      "notes": rows("SELECT n.*,c.name customer_name FROM customer_notes n JOIN customers c ON c.id=n.customer_id ORDER BY n.created_at DESC"),
      "followups": rows("SELECT f.*,c.name customer_name FROM followups f JOIN customers c ON c.id=f.customer_id ORDER BY f.status,f.due_date")}


@app.post("/api/relationships/contacts", status_code=201)
def add_contact(body: ContactIn): return insert("contacts", body.model_dump())


@app.post("/api/relationships/interactions", status_code=201)
def add_interaction(body: InteractionIn): return insert("interactions", body.model_dump())


@app.post("/api/relationships/notes", status_code=201)
def add_note(body: NoteIn): return insert("customer_notes", body.model_dump())


@app.post("/api/relationships/followups", status_code=201)
def add_followup(body: FollowupIn): return insert("followups", body.model_dump())


@app.get("/api/suppliers")
def suppliers(): return rows("SELECT * FROM suppliers ORDER BY name")


@app.post("/api/suppliers", status_code=201)
def add_supplier(body: SupplierIn, _: dict = Depends(require_roles("admin"))): return insert("suppliers", body.model_dump())


@app.get("/api/purchases")
def purchases(): return rows("SELECT p.*,s.name supplier_name FROM purchase_orders p JOIN suppliers s ON s.id=p.supplier_id ORDER BY p.ordered_at DESC")


@app.post("/api/purchases", status_code=201)
def add_purchase(body: PurchaseIn, _: dict = Depends(require_roles("admin"))): return create_purchase(body)


@app.get("/api/finance/payables")
def payables(): return rows("SELECT a.*,s.name supplier_name FROM accounts_payable a LEFT JOIN suppliers s ON s.id=a.supplier_id ORDER BY a.due_date")


@app.post("/api/finance/payables", status_code=201)
def add_payable(body: PayableIn, _: dict = Depends(require_roles("admin"))): return insert("accounts_payable", body.model_dump())


@app.get("/api/finance/receivables")
def receivables(): return rows("SELECT a.*,c.name customer_name FROM accounts_receivable a LEFT JOIN customers c ON c.id=a.customer_id ORDER BY a.due_date")


@app.post("/api/finance/receivables", status_code=201)
def add_receivable(body: ReceivableIn, _: dict = Depends(require_roles("admin"))): return insert("accounts_receivable", body.model_dump())


@app.get("/api/finance/overview")
def finance(): return financial_overview()


@app.get("/api/integrations/status")
def integration_status(): return NoExternalAdapter().health()


@app.get("/ready")
def readiness():
    try:
        rows("SELECT 1 ready")
        return {"status": "ready", "checks": {"database": "ok", "external_connectors": "not_required"}}
    except Exception as exc:
        return JSONResponse({"status": "not_ready", "error": type(exc).__name__}, status_code=503)


@app.get("/api/audit")
def audit_entries(_: dict = Depends(require_roles("admin"))):
    return rows("SELECT * FROM audit_log ORDER BY created_at DESC,id DESC LIMIT 200")


@app.post("/api/recommendations/refresh")
def refresh_recommendations(_: dict = Depends(require_roles("admin", "operations"))): return generate_recommendations()


@app.get("/api/recommendations")
def recommendations(): return rows("SELECT * FROM recommendations ORDER BY status,severity,created_at DESC")


@app.post("/api/recommendations/{recommendation_id}/{decision}")
def recommendation_decision(recommendation_id: int, decision: str, request: Request,
                            _: dict = Depends(require_roles("admin", "operations"))):
    return decide_recommendation(recommendation_id, decision, request.state.user)


@app.get("/api/dashboard")
def dashboard_data():
    business = rows("""SELECT (SELECT COUNT(*) FROM customers) customers,(SELECT COUNT(*) FROM opportunities) opportunities,
      (SELECT COUNT(*) FROM products) products,(SELECT COUNT(*) FROM orders) orders,
      (SELECT COALESCE(SUM(total),0) FROM orders) revenue""")[0]
    return {"business": business, "llmops": observability_summary(), "recent_runs": ai_runs()[:8]}


@app.get("/", response_class=HTMLResponse)
def dashboard():
    from app.ui import PAGE
    return PAGE
