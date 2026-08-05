from app.db import connection, init_db
from app.auth import hash_password


def seed() -> None:
    init_db()
    with connection() as conn:
        conn.execute("INSERT OR IGNORE INTO customers(id,name,email,segment) VALUES (1,'Acme Brasil','ops@acme.test','Enterprise'),(2,'Aurora Labs','hello@aurora.test','Startup')")
        conn.execute("INSERT OR IGNORE INTO products(id,sku,name,price,stock) VALUES (1,'AI-START','AI Starter',1490,20),(2,'AI-SCALE','AI Scale',5990,8),(3,'OPS-ADD','Ops Add-on',790,50)")
        conn.execute("INSERT OR IGNORE INTO opportunities(id,customer_id,title,value,stage,probability) VALUES (1,1,'Expansao IA',25000,'proposal',0.7),(2,2,'Piloto operacional',8000,'qualification',0.35)")
        conn.execute("INSERT OR IGNORE INTO prompt_versions(name,version,template,status) VALUES ('executive-summary','1.0.0','Resuma as metricas empresariais para: {question}','active')")
        conn.execute("INSERT OR IGNORE INTO prompt_versions(name,version,template,status) VALUES ('executive-copilot-router','2.0.0','Roteamento deterministico PT-BR com consultas em allowlist','active')")
        conn.execute("INSERT OR IGNORE INTO prompt_versions(name,version,template,status) VALUES ('grounded-business-answer','1.0.0','Responda somente com os fatos internos verificados','active')")
        conn.execute("INSERT OR IGNORE INTO users(id,email,display_name,password_hash,role,company_id) VALUES (1,'admin@orbit.local','Demo Admin',?,'admin','demo')", (hash_password("orbit-demo"),))
        conn.execute("INSERT OR IGNORE INTO users(id,email,display_name,password_hash,role,company_id) VALUES (2,'ops@orbit.local','Demo Operações',?,'operations','demo')", (hash_password("orbit-ops"),))
        conn.execute("INSERT OR IGNORE INTO contacts(id,customer_id,name,email,phone,title) VALUES (1,1,'Marina Costa','marina@acme.test','+55 11 99999-1000','Head de Operações'),(2,2,'Rafael Lima','rafael@aurora.test',NULL,'Founder')")
        conn.execute("INSERT OR IGNORE INTO interactions(id,customer_id,contact_id,channel,summary) VALUES (1,1,1,'meeting','Revisão do plano de expansão de IA'),(2,2,2,'email','Envio da proposta do piloto operacional')")
        conn.execute("INSERT OR IGNORE INTO customer_notes(id,customer_id,body) VALUES (1,1,'Prioridade em governança e previsibilidade de custos.')")
        conn.execute("INSERT OR IGNORE INTO followups(id,customer_id,title,due_date,status) VALUES (1,1,'Agendar workshop técnico','2026-08-10','open'),(2,2,'Confirmar escopo do piloto','2026-08-08','open')")
        conn.execute("INSERT OR IGNORE INTO suppliers(id,name,tax_id,email,status) VALUES (1,'Nexus Hardware','12.345.678/0001-90','financeiro@nexus.test','active'),(2,'Cloud Parts Brasil','98.765.432/0001-10','vendas@cloudparts.test','active')")
        conn.execute("INSERT OR IGNORE INTO purchase_orders(id,supplier_id,status,total,ordered_at) VALUES (1,1,'received',6500,'2026-08-01 10:00:00')")
        conn.execute("INSERT OR IGNORE INTO purchase_order_items(id,purchase_order_id,product_id,quantity,unit_cost) VALUES (1,1,2,5,1300)")
        conn.execute("INSERT OR IGNORE INTO accounts_payable(id,supplier_id,purchase_order_id,description,amount,due_date,status) VALUES (1,1,1,'Compra inicial AI Scale',6500,'2026-08-15','open'),(2,2,NULL,'Serviços de componentes',1800,'2026-08-20','open')")
        conn.execute("INSERT OR IGNORE INTO accounts_receivable(id,customer_id,order_id,description,amount,due_date,status) VALUES (1,1,NULL,'Projeto de expansão IA',12000,'2026-08-12','open'),(2,2,NULL,'Entrada do piloto',4000,'2026-08-09','received')")
    from app.rag import ingest_document
    ingest_document("Política Comercial Orbit", None, "politica-comercial.md", "all", 1)
    ingest_document("Procedimento de Estoque", None, "procedimento-estoque.md", "operations", 1)


if __name__ == "__main__":
    seed()
