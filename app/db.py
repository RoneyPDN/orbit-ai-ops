from contextlib import contextmanager
from pathlib import Path
import sqlite3

from app.config import settings


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS customers (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
 segment TEXT NOT NULL DEFAULT 'SMB', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS opportunities (
 id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
 title TEXT NOT NULL, value REAL NOT NULL CHECK(value >= 0), stage TEXT NOT NULL,
 probability REAL NOT NULL CHECK(probability BETWEEN 0 AND 1), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS products (
 id INTEGER PRIMARY KEY, sku TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
 price REAL NOT NULL CHECK(price >= 0), stock INTEGER NOT NULL CHECK(stock >= 0)
);
CREATE TABLE IF NOT EXISTS orders (
 id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
 status TEXT NOT NULL DEFAULT 'confirmed', total REAL NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS order_items (
 id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id),
 product_id INTEGER NOT NULL REFERENCES products(id), quantity INTEGER NOT NULL CHECK(quantity > 0),
 unit_price REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS prompt_versions (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, version TEXT NOT NULL, template TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(name, version)
);
CREATE TABLE IF NOT EXISTS ai_runs (
 id TEXT PRIMARY KEY, trace_id TEXT NOT NULL, use_case TEXT NOT NULL,
 model_provider TEXT NOT NULL, model_name TEXT NOT NULL, model_version TEXT NOT NULL,
 prompt_name TEXT NOT NULL, prompt_version TEXT NOT NULL,
 input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, estimated_cost_usd REAL NOT NULL,
 latency_ms REAL NOT NULL, status TEXT NOT NULL, error_type TEXT, tools_json TEXT NOT NULL DEFAULT '[]',
 output_text TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS evaluations (
 id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES ai_runs(id), metric TEXT NOT NULL,
 score REAL NOT NULL, evaluator TEXT NOT NULL, notes TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS feedback (
 id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES ai_runs(id), rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
 comment TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, display_name TEXT NOT NULL,
 password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'admin', company_id TEXT NOT NULL DEFAULT 'demo'
);
CREATE TABLE IF NOT EXISTS contacts (
 id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id), name TEXT NOT NULL,
 email TEXT, phone TEXT, title TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS interactions (
 id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id), contact_id INTEGER REFERENCES contacts(id),
 channel TEXT NOT NULL, summary TEXT NOT NULL, occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS customer_notes (
 id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id), body TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS followups (
 id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id), title TEXT NOT NULL,
 due_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS suppliers (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, tax_id TEXT UNIQUE, email TEXT,
 status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS purchase_orders (
 id INTEGER PRIMARY KEY, supplier_id INTEGER NOT NULL REFERENCES suppliers(id), status TEXT NOT NULL DEFAULT 'received',
 total REAL NOT NULL CHECK(total >= 0), ordered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS purchase_order_items (
 id INTEGER PRIMARY KEY, purchase_order_id INTEGER NOT NULL REFERENCES purchase_orders(id),
 product_id INTEGER NOT NULL REFERENCES products(id), quantity INTEGER NOT NULL CHECK(quantity > 0), unit_cost REAL NOT NULL CHECK(unit_cost >= 0)
);
CREATE TABLE IF NOT EXISTS accounts_payable (
 id INTEGER PRIMARY KEY, supplier_id INTEGER REFERENCES suppliers(id), purchase_order_id INTEGER REFERENCES purchase_orders(id),
 description TEXT NOT NULL, amount REAL NOT NULL CHECK(amount >= 0), due_date TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','paid','overdue','cancelled')), paid_at TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS accounts_receivable (
 id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), order_id INTEGER REFERENCES orders(id),
 description TEXT NOT NULL, amount REAL NOT NULL CHECK(amount >= 0), due_date TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','received','overdue','cancelled')), received_at TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_log (
 id INTEGER PRIMARY KEY, actor_user_id INTEGER REFERENCES users(id), actor_email TEXT,
 action TEXT NOT NULL, resource TEXT NOT NULL, status_code INTEGER NOT NULL,
 details_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS recommendations (
 id INTEGER PRIMARY KEY, category TEXT NOT NULL, severity TEXT NOT NULL,
 title TEXT NOT NULL, rationale TEXT NOT NULL, action_json TEXT NOT NULL DEFAULT '{}',
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
 decided_by INTEGER REFERENCES users(id), decided_at TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS knowledge_documents (
 id INTEGER PRIMARY KEY, title TEXT NOT NULL, source_name TEXT NOT NULL, source_type TEXT NOT NULL,
 access_role TEXT NOT NULL DEFAULT 'all' CHECK(access_role IN ('all','admin','operations')),
 content_sha256 TEXT NOT NULL UNIQUE, chunk_count INTEGER NOT NULL DEFAULT 0,
 created_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS knowledge_chunks (
 id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES knowledge_documents(id),
 chunk_index INTEGER NOT NULL, content TEXT NOT NULL, embedding_json TEXT NOT NULL,
 embedding_version TEXT NOT NULL, index_version TEXT NOT NULL,
 UNIQUE(document_id,chunk_index)
);
"""


def init_db(path: Path | None = None) -> None:
    target = path or settings.database_path
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(target) as conn:
        conn.executescript(SCHEMA)


@contextmanager
def connection(path: Path | None = None):
    target = path or settings.database_path
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows(query: str, params: tuple = ()) -> list[dict]:
    with connection() as conn:
        return [dict(row) for row in conn.execute(query, params).fetchall()]
