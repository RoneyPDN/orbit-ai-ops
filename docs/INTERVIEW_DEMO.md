# Demonstração para entrevistas

Roteiro de 8 a 10 minutos para apresentar o Orbit como trabalho de AI Engineer aplicado a um produto empresarial, não apenas como chatbot.

## Preparação

```bash
python -m pip install -e ".[dev]"
python -m app.seed
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Abra `http://127.0.0.1:8000/login`. Use `admin@orbit.local` / `orbit-demo`; reserve `ops@orbit.local` / `orbit-ops` para demonstrar autorização.

## Roteiro

1. **Produto nativo (1 min):** mostre CRM, relacionamento, estoque, vendas, compras e financeiro operando no SQLite, sem ERP/CRM externo. Em integrações, destaque o adapter `not_configured`.
2. **Copiloto factual (1 min):** pergunte sobre receita, pipeline ou estoque. Explique a allowlist de consultas parametrizadas, custo/tokens zero e a fronteira pronta para um provedor futuro.
3. **LLMOps (1 min):** abra uma run e mostre intenção, fontes, ferramentas, decisão, versões, latência, avaliação e feedback.
4. **LangGraph isolado (1 min):** execute risco de estoque e percorra os nós `load_context`, `assess_risk` e o ramo condicional. Reforce que o restante do produto não depende do LangGraph.
5. **Inteligência explicável (2 min):** atualize recomendações. Mostre as três regras possíveis: estoque `<=10`, caixa aberto negativo e oportunidade por valor ponderado. Diga explicitamente: “são heurísticas determinísticas, não ML”.
6. **Human-in-the-loop (1 min):** aprove ou rejeite uma recomendação. Mostre a run de provedor humano e `business_action_executed: false`; a decisão é registrada, mas nenhuma compra/follow-up é disparado.
7. **Segurança e auditoria (1 min):** consulte `/api/audit` como admin; depois entre como operations e demonstre `403` numa mutação financeira/compra e acesso permitido à revisão de recomendações.
8. **Operação (1 min):** mostre `/health` e `/ready`, explique backup SQLite e a trajetória para container/PostgreSQL/OpenTelemetry.

## Extensão da demo: RAG local (2 minutos)

1. Mostre um documento de demonstração já ingerido e explique que políticas/procedimentos vivem na base de conhecimento, enquanto receita, estoque e pipeline continuam no banco estruturado.
2. Consulte uma pergunta cuja resposta exista no documento. Aponte os chunks e as citações recuperadas antes de avaliar a redação final.
3. Abra o trace: mostre rota RAG, fonte/documento/chunk, score, versão do índice/embedding, latência, tokens/custo e feedback.
4. Mostre `GET /api/knowledge/status`: o marco usa `hashing-vector-v1-256` e `orbit-knowledge-v1`; embedding Ollama está explicitamente indisponível. Destaque o hashing como baseline lexical reproduzível — não como ML ou semântica equivalente — e que nenhum modelo foi baixado silenciosamente.
5. Se o Gemma estiver ativo, explique que ele sintetiza apenas o contexto recuperado. Compare recuperação, groundedness e fluência como dimensões diferentes de qualidade.

Mensagem central para o entrevistador: o Orbit combina fatos relacionais governados e conhecimento documental citável sem confundir as duas fontes. O valor de engenharia está no pipeline reproduzível, permissões, proveniência, avaliação e observabilidade — não apenas na resposta do modelo.

## Decisões para discutir

- Monólito modular e SQLite reduzem o atrito da demo, preservando transações e limites de domínio.
- Regras locais criam um baseline reproduzível; um modelo só deve substituí-las após backtesting e ganho mensurável.
- LangGraph aparece onde estado e ramificação são úteis, não como dependência arquitetural universal.
- Aprovação é separada de execução para evitar automação irreversível; o próximo passo exige idempotência, revalidação e rollback.
- Telemetria unifica runs determinísticas, grafo e decisões humanas, preparando comparações por versão, qualidade, custo e latência.
- Adapters mantêm integrações nas bordas e não fingem conectores que ainda não existem.

## Limites que devem ser declarados

- Credenciais são públicas e exclusivas da demonstração; sessões vivem em memória.
- RBAC é pequeno, sem multi-tenancy efetivo nem identidade corporativa.
- Auditoria é persistida, mas não imutável nem exportada.
- Recomendações não são previsões de ML e não executam ações.
- SQLite não oferece a concorrência/HA esperada em produção.
- Não há deploy público, APIs pagas, canais externos ou dados reais.
- O vector store SQLite faz busca exata em memória/processo e não oferece ANN ou escala de produção; o hashing é um baseline lexical, não um embedding neural.
- O recorte não possui OCR, parsing rico, antivírus nem ACL documental multi-tenant; use apenas documentos de demonstração.

## Próximos marcos

Priorize dataset temporal e backtesting, execução governada/idempotente, permissões granulares, migrações/PostgreSQL, OpenTelemetry e um primeiro adapter real somente após escolher o sistema-alvo. Para LLMs, mantenha a allowlist de ferramentas, registre uso real e promova versões apenas após gates de qualidade, custo e latência.
