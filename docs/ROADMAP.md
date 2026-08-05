# Roadmap

O roadmap é orientado a incrementos demonstráveis. Cada marco deve terminar com contratos, testes, telemetria e uma breve avaliação, e não apenas com novas telas ou chamadas de modelo.

## Marco 1 — Vertical slice local

Objetivo: provar o domínio empresarial e um fluxo de IA observável de ponta a ponta, sem credenciais.

- API para clientes, oportunidades, produtos/estoque e pedidos.
- Persistência SQLite e seed reproduzível.
- Grafo LangGraph para análise de risco de ruptura.
- Ferramentas locais para catálogo, estoque e sinais de vendas.
- Recomendação determinística versionada.
- Registro de execução com custo, tokens, latência, falhas e ferramentas.
- Avaliações, feedback e resumo operacional.
- Testes de regras críticas, API e orquestração.
- Documentação de execução e arquitetura.

Critério de saída: uma pessoa deve clonar, instalar, popular e demonstrar todo o fluxo localmente em poucos minutos.

## Marco 2 — Experiência e qualidade de IA

- Dashboard web para funil, estoque, recomendações e traces.
- Dataset dourado de cenários de estoque, incluindo casos-limite.
- Runner de avaliação offline e comparação entre versões.
- Métricas por nó do LangGraph e explicação dos sinais usados.
- Registro e promoção de prompts (`draft`, `candidate`, `active`, `retired`).
- Limites de orçamento com alertas e política de fallback.
- Exportação estruturada de traces e métricas.

Critério de saída: uma versão candidata só pode ser promovida após superar limiares de qualidade, custo e latência.

## Marco 2.1 — ERP nativo leve

- Fornecedores e pedidos de compra vinculados ao catálogo.
- Reposição de estoque e geração de contas a pagar na transação de compra.
- Geração de contas a receber na transação de venda.
- Lançamentos avulsos, listas de vencimentos e estados de liquidação.
- Visão financeira de saldos aberto, realizado e projetado, baseada no ledger interno.
- Dashboard com visões de operações e finanças e seed significativo.
- Porta `BusinessSystemAdapter` e adapter local que explicita a ausência de conector.

Critério de saída: compras e vendas devem atualizar estoque e respectivos títulos de forma atômica; a demo deve operar inteiramente com dados nativos e declarar claramente que nenhuma integração externa está configurada.

## Marco 3 — Governança empresarial e inteligência transparente (concluído no recorte local)

- RBAC local com papéis `admin` e `operations` e negação explícita em mutações sensíveis.
- Auditoria persistida para mutações autenticadas e consulta administrativa.
- Recomendações determinísticas de estoque, caixa e próxima melhor ação, identificadas como heurísticas não-ML.
- Fila com estados `pending`, `approved` e `rejected`, decisão humana e nenhuma execução automática.
- Registro das heurísticas e decisões humanas na trilha LLMOps.
- Probes de liveness/readiness, guia de operação e roteiro de entrevista.

Critério de saída: um entrevistador deve conseguir comparar papéis, rastrear uma mutação, gerar uma recomendação explicável e comprovar que nenhuma ação sensível ocorre sem decisão humana.

## Marco 3.1 — IA aplicada ao restante do negócio

### Incremento local — provedor Ollama (em implementação)

- Adapter opt-in para uma runtime Ollama local, configurado para `gemma4:e2b`.
- Detecção separada de runtime acessível e modelo disponível, exposta sem simular prontidão.
- Modo determinístico preservado para operação sem runtime, modelo ou credenciais; a repetição após falha do provider é explícita, sem esconder erros.
- Telemetria de modelo, tokens reportados, latência, falha e custo monetário local zero.
- Documentação explícita de que custo de compute/energia existe, embora não seja atribuído por execução.
- Nenhum download automático de modelo e nenhuma exposição pública da runtime.

Critério de saída: com Ollama/modelo disponível, uma chamada real deve ser rastreável; sem eles, o painel deve explicar o estado e todo o produto deve continuar operando pelo caminho determinístico.

- Previsão de demanda com baseline estatístico e backtesting temporal.
- Recomendação de próxima melhor ação para oportunidades.
- Busca em conhecimento com ingestão, citações e avaliação de recuperação.
- Separar aprovação e execução idempotente de ações sensíveis, com revalidação e rollback.
- Catálogo de ferramentas com permissões, idempotência e auditoria.
- Experimentos A/B ou shadow traffic entre versões.

Critério de saída: cada caso de uso apresenta baseline, métrica de negócio e mecanismo de rollback.

## Marco 3.2 — Conhecimento empresarial com RAG local

- Base documental separada dos fatos estruturados de CRM/ERP.
- Ingestão local validada, chunking com sobreposição e seed de documentos demonstrativos.
- Vector store persistente no SQLite, com identidade de documento/chunk, versão de índice e metadados de embedding.
- Hashing determinístico `hashing-vector-v1-256` como baseline offline declarado; embedding Ollama explicitamente indisponível e planejado, sem download automático.
- Recuperação top-k com fontes citadas e contexto restrito para geração Gemma opt-in.
- RBAC, validação de arquivos e ausência de exposição pública dos documentos.
- LLMOps para fontes/chunks, versões, latência, tokens/custo, erros, avaliação e feedback.

Critério de saída: uma pergunta sobre política ou procedimento deve recuperar trechos persistidos, responder sem inventar fatos ausentes, citar suas fontes e deixar um trace reproduzível; a indisponibilidade de embeddings Ollama deve ser explícita e não impedir o baseline local.

Próximas evoluções: dataset dourado de retrieval, métricas recall@k/MRR/groundedness, reranking, embeddings multilíngues avaliados, parsing de PDF/Office, ACL por documento/tenant, remoção e reindexação governadas e migração para pgvector/Qdrant apenas quando escala justificar.

## Marco 4 — Plataforma pronta para integração

- PostgreSQL, migrações e isolamento multi-tenant.
- Provedor de identidade, RBAC granular/multi-tenant e auditoria imutável/exportável.
- Workers assíncronos, retry, timeout, circuit breaker e dead-letter queue.
- OpenTelemetry e integração opcional com backends de métricas/traces.
- Portas de conectores para ERP, CRM e data warehouse.
- Evolução da porta existente com mapeamento de IDs, cursores, idempotência e resolução de conflitos.
- Primeiro conector real de referência com sincronização incremental e deduplicação, somente após escolha explícita do sistema-alvo.
- Contratos de eventos e webhooks versionados.

Critério de saída: conectores podem ser instalados ou removidos sem alterar o núcleo do domínio.

## Marco 5 — Produção e governança

- CI/CD com testes, avaliação de IA e análise de segurança como gates.
- Infraestrutura como código e ambientes separados.
- SLOs de disponibilidade, latência, qualidade e custo.
- Detecção de drift de dados e desempenho.
- Políticas de retenção, PII, explicabilidade e aprovação.
- Runbooks, backups testados e recuperação de desastre.
- Relatórios executivos de valor, risco e consumo de IA.

Critério de saída: o sistema possui evidências operacionais e controles proporcionais a um ambiente empresarial real.

## Backlog técnico priorizado

1. Consolidar contratos e testes do vertical slice.
2. Medir latência por nó e separar tokens estimados de tokens reportados por provedor.
3. Criar dataset de avaliação versionado no repositório.
4. Implementar alertas de 50%, 80% e 100% do orçamento.
5. Endurecer o adaptador Ollama opcional com limites de concorrência, circuit breaker e métricas de compute, mantendo o modo offline como fallback.
6. Introduzir migrações de banco antes de expandir o esquema.
7. Evoluir o ledger com baixa/recebimento, centros de custo e projeção por período antes de requisitos contábeis avançados.
8. Definir a estratégia de conflito e identidade externa antes do primeiro adapter real.
