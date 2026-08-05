# Orbit AI Ops

> Plataforma empresarial AI-native construída como projeto de portfólio para demonstrar engenharia de IA aplicada a um produto completo — domínio transacional, agentes, RAG, LLMOps, governança e operação local — e não apenas uma interface de chat.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-local-003B57?logo=sqlite&logoColor=white)
![Tests](https://img.shields.io/badge/tests-80%20passing-2ea44f)
![Runtime](https://img.shields.io/badge/runtime-local--first-6f42c1)

## Visão rápida para recrutadores

O Orbit reúne, em um único monólito modular executável sem serviços pagos:

- CRM, relacionamento, catálogo, estoque, vendas, fornecedores, compras e financeiro nativos;
- copiloto determinístico em português e geração opcional com `gemma4:e2b` via runtime Ollama local;
- diagnóstico executivo composto sobre receita, pipeline, estoque, riscos e caixa;
- RAG persistente para políticas e procedimentos, separado dos dados estruturados;
- fluxo LangGraph isolado para análise de risco de estoque;
- observabilidade de IA por execução: trace, rota, fontes, ferramentas, modelo, prompt, versões, tokens, latência, custo, erros, avaliações e feedback;
- RBAC, auditoria e recomendações heurísticas com aprovação humana.

O projeto é intencionalmente transparente: o embedding atual é `hashing-vector-v1-256`, uma representação determinística local — **não um modelo neural**. O Gemma é opcional, não é baixado automaticamente e o modo determinístico continua sendo o padrão.

## Arquitetura em um minuto

```mermaid
flowchart LR
    UI["Dashboard local"] --> API["FastAPI + RBAC"]
    API --> DOMAIN["CRM + ERP + Finanças"]
    DOMAIN --> DB[("SQLite")]
    API --> ROUTER["Roteador determinístico PT-BR"]
    ROUTER --> DB
    ROUTER --> RAG["RAG local + citações"]
    RAG --> VEC[("Vetores persistidos no SQLite")]
    ROUTER --> GEMMA["Ollama / gemma4:e2b opcional"]
    API --> GRAPH["LangGraph: risco de estoque"]
    ROUTER --> OPS["LLMOps + avaliações"]
    GEMMA --> OPS
    GRAPH --> OPS
    OPS --> DB
```

### O que avaliar neste repositório

1. **Arquitetura pragmática:** fronteiras claras sem infraestrutura prematura.
2. **Grounding:** consultas allowlisted e contexto factual antes da geração.
3. **Operação de IA:** custo, latência, qualidade, falhas e versões são dados de produto.
4. **Segurança:** papéis, trilha de auditoria, ingestão documental restrita e aprovação humana.
5. **Honestidade técnica:** heurísticas, embeddings e integrações planejadas são nomeados pelo que realmente são.

Plataforma empresarial AI-native para demonstrar, em um único produto, engenharia de software, dados, agentes e LLMOps. O Orbit não depende de ERP ou CRM externo: clientes, oportunidades, catálogo, estoque e pedidos pertencem ao próprio domínio. Conectores poderão ser adicionados depois, nas bordas da arquitetura.

O marco atual é deliberadamente local e reproduzível. A API usa SQLite, inclui dados de demonstração e oferece um copiloto factual em português sem credenciais nem serviços pagos. Um fluxo pequeno e separado de análise de risco de estoque usa LangGraph de forma real: consulta sinais operacionais, classifica o risco, gera uma recomendação e persiste uma trilha de execução observável.

## O que o marco demonstra

- CRM próprio: clientes e oportunidades comerciais.
- Operações próprias: produtos, posição de estoque, pedidos e itens.
- Orquestração com estado, nós e ferramentas explícitas usando LangGraph.
- Telemetria por execução: trace, caso de uso, modelo e versão, prompt e versão, tokens, custo estimado, latência, status, erro, ferramentas e saída.
- Fundação de qualidade: avaliações associadas a execuções e feedback humano.
- Operação offline por padrão, com modelo local determinístico para a demonstração.
- Copiloto executivo que interpreta um conjunto explícito de intenções em português e responde com fatos consultados no banco local.
- Dashboard responsivo e autocontido, sem CDN nem etapa de build, com visão executiva, relacionamento, copiloto e inspeção de runs.
- Contexto de relacionamento nativo: contatos, interações, notas e follow-ups por cliente.
- ERP nativo leve: fornecedores, pedidos de compra, contas a pagar, contas a receber e fluxo de caixa interno.
- Integração futura por porta/adapters, com um adaptador local que declara explicitamente que nenhum ERP/CRM externo está configurado.
- Segurança demonstrável com RBAC local (`admin` e `operations`) e auditoria persistida das mutações HTTP relevantes.
- Central de recomendações governadas: regras transparentes para estoque, caixa e próxima melhor ação, sempre sujeitas a aprovação humana.
- Operabilidade local com probes separados de liveness (`/health`) e readiness (`/ready`) e runbooks de backup, restauração e diagnóstico.

## Stack e decisões

- **Python 3.11+ e FastAPI:** contratos tipados, documentação OpenAPI automática e uma base familiar para serviços de IA.
- **LangGraph:** torna o fluxo empresarial inspecionável e evolutivo; cada etapa modifica um estado explícito em vez de esconder decisões em uma chamada monolítica.
- **SQLite:** reduz o atrito do primeiro marco e mantém integridade referencial. A camada de acesso pode evoluir para PostgreSQL sem mudar o domínio da API.
- **Pydantic:** valida entradas e saídas na fronteira HTTP.
- **pytest:** cobre regras essenciais, API e comportamento do fluxo.
- **Arquitetura de portas e adapters:** `BusinessSystemAdapter` separa sincronizações opcionais do modelo nativo; nenhum conector, SDK ou credencial externa é necessário neste marco.

Não há SDK de provedor de LLM no caminho crítico. No modo local, tokens e custo são corretamente registrados como zero: não existe inferência escondida nem uma falsa estimativa de consumo. A fronteira `AIProvider` reserva a futura geração por modelo hospedado, que deverá devolver texto, identidade/versão do modelo, uso e custo para a mesma trilha de observabilidade.

### Provedor local opcional: Ollama + `gemma4:e2b`

O Orbit também possui uma integração **opt-in** com uma runtime Ollama já instalada no computador. O modelo configurado para esta demonstração é `gemma4:e2b`. A aplicação não instala Ollama, não baixa modelos, não usa credenciais e não declara o modelo como disponível sem antes consultar a runtime local.

- O modo determinístico continua sendo o padrão e o fallback seguro.
- O provedor é escolhido por consulta: `provider: "deterministic"` (padrão) ou `provider: "local_llm"`. Indisponibilidade, timeout ou erro de Ollama geram uma falha observável nessa tentativa; o cliente pode repetir explicitamente no modo determinístico, que continua disponível.
- O painel/endpoint de status distingue claramente `configured`, runtime acessível e modelo disponível. “Configurado” não significa “pronto”.
- Chamadas reais registram provedor/modelo, latência, status/erro e tokens reportados pela runtime quando disponíveis. Ausência de contagem é preservada como limitação, não inventada.
- O custo monetário estimado do provedor local é `US$ 0` porque não existe tarifa de API. Isso **não significa computação grátis**: CPU/GPU, memória, energia, depreciação e operação do host não são monetizados neste marco.

Consulte [Operações](docs/OPERATIONS.md) para configuração e diagnóstico. O nome do modelo é uma tag da runtime local; se `gemma4:e2b` não estiver instalado, o Orbit informa essa condição e permanece funcional no modo determinístico. O projeto deliberadamente não executa `ollama pull`.

## Copiloto executivo local

O endpoint `POST /api/ai/run` recebe uma pergunta livre, normaliza português (incluindo acentos) e escolhe uma rota em uma allowlist. Ele **não** transforma texto do usuário em SQL. Cada rota chama consultas predefinidas; filtros por entidade usam parâmetros SQLite. Isso torna a demonstração previsível, testável e resistente a injeção de SQL.

| Intenção | Perguntas de exemplo | Dados consultados |
| --- | --- | --- |
| visão da empresa | `Qual é a situação da operação?` | clientes, oportunidades, produtos e pedidos |
| clientes | `Quantos clientes existem?` ou uma pergunta com nome/e-mail conhecido | clientes; para entidade específica, pipeline e pedidos associados |
| oportunidades | `Como está o pipeline?` | oportunidades e clientes, com valor total e ponderado por estágio |
| produtos | `Mostre o catálogo` ou `Qual o preço do SKU ...?` | produtos, preços e estoque |
| estoque | `Quais produtos estão com estoque baixo?` | produtos; o limiar local de atenção é 10 unidades |
| pedidos | `Qual o total e ticket médio dos pedidos?` | pedidos, itens e clientes |
| receita | `Qual a receita?` ou receita de um cliente/produto conhecido | pedidos, itens e clientes |

Nomes, e-mails e SKUs presentes na pergunta podem restringir a resposta a uma entidade conhecida. Perguntas fora dessas intenções recebem orientação para reformulação; o copiloto não inventa uma resposta, não faz busca semântica, não executa comandos e não é um assistente de propósito geral.

Cada consulta gera `run_id`/`trace_id` e registra intenção, rota, fontes, entidades reconhecidas, decisão, etapas, ferramentas lógicas, status, latência, modelo/prompt/versão e avaliação de rota suportada. Feedback humano continua associado à execução. A UI expõe esses dados para inspeção.

## ERP nativo leve e finanças

## Base de conhecimento e RAG local

O Orbit separa deliberadamente dois tipos de contexto. Dados estruturados de clientes, pedidos, pipeline, estoque e finanças continuam sendo consultados por rotas SQL allowlisted no ERP/CRM. Políticas, procedimentos, catálogo descritivo, contratos e outros textos empresariais entram em uma **base de conhecimento documental** e são recuperados por RAG. A resposta e a telemetria identificam qual origem foi usada; um documento nunca é apresentado como registro transacional.

O pipeline local ingere apenas formatos e tamanhos permitidos, normaliza o texto, divide-o em chunks com sobreposição, calcula embeddings e persiste documentos, chunks, vetores e metadados no SQLite. A busca calcula similaridade no processo e devolve trechos com citações de fonte. O índice e o provedor de embedding possuem versão explícita para que uma reindexação seja auditável.

- **Embedding ativo:** `hashing-vector-v1-256`, um embedding por hashing local, sem credenciais, persistente e adequado à demonstração lexical. Ele não é apresentado como modelo neural nem como busca semântica de qualidade equivalente.
- **Embedding Ollama:** não há modelo de embeddings Ollama instalado/configurado neste marco. O estado aparece explicitamente como indisponível; o Orbit não reutiliza indevidamente o Gemma de geração nem baixa outro modelo silenciosamente.
- **Geração:** o Gemma local pode sintetizar exclusivamente os chunks recuperados; sem provedor de geração, a recuperação e as citações permanecem demonstráveis.
- **Observabilidade:** consultas registram rota RAG, documentos/chunks/fontes recuperados, versão de índice e embedding, latência de recuperação/geração, tokens reportados, custo local transparente, status, erro, avaliação e feedback.
- **Segurança:** ingestão e consulta exigem sessão e respeitam RBAC; nomes, tipo, tamanho e conteúdo são validados. Arquivos não são publicados como estáticos nem fornecidos ao modelo fora dos chunks autorizados.

O recorte é uma base local para portfólio, não um DMS: ainda não há OCR, parsing rico de tabelas, ACL por documento/tenant, antivírus, versionamento editorial, retenção legal ou proteção completa contra prompt injection documental.

Na ingestão administrativa, arquivos devem estar em `data/knowledge`, ter extensão `.txt` ou `.md` e no máximo 500 KB; texto fornecido diretamente também é aceito pelo contrato validado. O índice atual é `orbit-knowledge-v1`. `admin` pode ingerir; a listagem e a recuperação filtram documentos pelo papel autenticado. Perguntas documentais são identificadas como `knowledge_rag` e retornam citações com documento, chunk e fonte.

O Orbit continua sendo a fonte operacional do cenário de demonstração. Fornecedores e compras pertencem ao mesmo domínio de produtos e estoque; contas a receber se conectam a clientes e pedidos de venda, enquanto contas a pagar podem se conectar a fornecedores e pedidos de compra.

- Confirmar um pedido de venda reduz o estoque e cria automaticamente um título a receber com vencimento em 30 dias, na mesma transação local.
- Registrar um pedido de compra com status `received` aumenta o estoque e cria automaticamente um título a pagar para a data informada.
- Títulos avulsos a pagar e a receber também podem ser registrados para representar despesas e receitas sem pedido associado.
- A visão financeira agrega valores abertos e realizados, saldo projetado (`recebíveis abertos - pagáveis abertos`), saldo realizado e uma linha do tempo de entradas/saídas por vencimento.

Essa visão é um ledger operacional simples, baseado nos dados internos; não representa conciliação bancária, contabilidade fiscal ou caixa confirmado por banco. O dashboard identifica a origem como `native_internal_ledger`.

### Conectores opcionais, não integrações existentes

`app/integrations/contracts.py` define a porta `BusinessSystemAdapter`, com operações conceituais para importar clientes/produtos, exportar pedidos e verificar saúde. O `NoExternalAdapter` é o adaptador ativo: retorna `configured: false` e operações `not_configured`. Ele torna o limite arquitetural demonstrável sem fingir uma sincronização.

Um conector futuro deve implementar o contrato, mapear IDs externos, tratar idempotência, paginação, retry e conflitos e ser habilitado por configuração. Nenhum serviço de terceiro, segredo ou credencial é usado agora; o núcleo permanece plenamente funcional sem ERP/CRM externo.

## Como executar

Pré-requisito: Python 3.11 ou superior.

```bash
python -m venv .venv
```

Ative o ambiente (`.venv\\Scripts\\activate` no Windows ou `source .venv/bin/activate` no macOS/Linux) e execute:

```bash
python -m pip install -e ".[dev]"
python -m app.seed
python -m uvicorn app.main:app --reload
```

A API fica em `http://127.0.0.1:8000`; a interface OpenAPI, em `http://127.0.0.1:8000/docs`.

O seed cria um acesso **somente para a demonstração local**:

```text
e-mail: admin@orbit.local
senha:  orbit-demo
```

E um perfil operacional com acesso deliberadamente mais restrito:

```text
e-mail: ops@orbit.local
senha:  orbit-ops
```

`admin` pode executar mutações financeiras/compras, consultar auditoria e revisar recomendações. `operations` pode gerar, aprovar ou rejeitar recomendações, mas recebe `403` nas mutações administrativas de fornecedores, compras e títulos financeiros. As demais rotas autenticadas permanecem compartilhadas neste recorte; isso é RBAC demonstrativo, não um modelo completo de permissões por recurso ou empresa.

A senha não é armazenada em texto puro (hash PBKDF2 com salt), o cookie de sessão é `HttpOnly`/`SameSite=Strict` e expira em oito horas. Ainda assim, usuário conhecido, sessões em memória e ausência de recuperação/MFA tornam esse login inadequado para publicação ou dados reais.

Atalhos equivalentes estão disponíveis no `Makefile`:

```bash
make install
make seed
make run
make test
```

Configurações opcionais:

| Variável | Padrão | Finalidade |
| --- | --- | --- |
| `ORBIT_DATABASE` | `data/orbit.db` | Caminho do banco SQLite |
| `ORBIT_AI_BUDGET_USD` | `25` | Orçamento mensal de IA usado na análise operacional |
| `ORBIT_LOCAL_LLM_URL` | `http://127.0.0.1:11434` | URL da runtime Ollama local |
| `ORBIT_LOCAL_LLM_MODEL` | `gemma4:e2b` | Tag exata do modelo local |
| `ORBIT_LOCAL_LLM_TIMEOUT` | `60` | Timeout HTTP por chamada, em segundos |

Use `GET /api/ai/provider/status` para verificar runtime e modelo, e envie `provider: "local_llm"` a `POST /api/ai/run` somente quando quiser optar pela inferência. Mantenha o endpoint ligado a loopback em uma demonstração local; não exponha a runtime na rede apenas para executar o Orbit.

O seed é indicado para ambiente de demonstração. Para testes, o projeto utiliza bancos temporários isolados.

## Roteiro de demonstração

1. Execute o seed e abra `/` para o dashboard ou `/docs` para a API interativa.
2. Consulte clientes, oportunidades, produtos e pedidos para apresentar o contexto operacional.
3. Abra a área de relacionamento para mostrar contatos, histórico de interações, notas e follow-ups vinculados aos clientes.
4. Abra operações para apresentar fornecedores e compras; mostre como uma compra recebida repõe estoque e origina uma conta a pagar.
5. Abra finanças para comparar contas a pagar/receber, saldo projetado, saldo realizado e vencimentos do fluxo de caixa.
6. Consulte o status de integrações e observe que o modo nativo está ativo sem conector externo configurado.
7. Pergunte ao copiloto sobre pipeline, receita, pedidos ou estoque e observe a resposta factual e a interpretação escolhida.
8. Inspecione a execução registrada: intenção, fontes, entidades, ferramentas, decisão, latência, tokens e custo.
9. Acione separadamente a análise LangGraph de risco de estoque para um produto e registre feedback.

## API

A especificação viva está em `/docs` e `/openapi.json`. Os recursos do marco ficam organizados nestes grupos:

| Método e rota | Responsabilidade |
| --- | --- |
| `GET /health` | saúde e versão da aplicação |
| `GET /ready` | prontidão do processo e acesso ao SQLite; conectores externos são opcionais |
| `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` | sessão local da demonstração |
| `GET/POST /api/customers` | listar e criar clientes |
| `GET/POST /api/opportunities` | listar e criar oportunidades |
| `GET/POST /api/products` | listar e criar produtos |
| `GET/POST /api/orders` | listar e criar pedidos; a criação valida e baixa estoque em transação |
| `GET/POST /api/suppliers` | listar e criar fornecedores nativos |
| `GET/POST /api/purchases` | listar e receber compras; a criação repõe estoque e gera conta a pagar em transação |
| `GET/POST /api/finance/payables` | listar e registrar contas a pagar, associáveis a fornecedor |
| `GET/POST /api/finance/receivables` | listar e registrar contas a receber, associáveis a cliente |
| `GET /api/finance/overview` | valores abertos/realizados, saldos e linha do tempo do fluxo de caixa interno |
| `GET /api/integrations/status` | declarar o estado do adapter; neste marco, nenhum conector externo está configurado |
| `GET /api/audit` | últimas 200 entradas da auditoria; somente `admin` |
| `POST /api/recommendations/refresh` | recalcular candidatos por heurísticas locais; `admin` ou `operations` |
| `GET /api/recommendations` | listar recomendações e seus estados |
| `POST /api/recommendations/{id}/{approved|rejected}` | registrar decisão humana; não executa ação empresarial |
| `GET /api/ai/provider/status` | verificar alcance da runtime Ollama e disponibilidade do modelo configurado |
| `GET /api/knowledge/status` | estado do vector store, documentos/chunks e versões de embedding/índice |
| `GET /api/knowledge/documents` | listar somente documentos autorizados para o papel autenticado |
| `POST /api/knowledge/documents` | ingerir texto ou arquivo local seguro; somente `admin` |
| `POST /api/ai/run` | copiloto factual determinístico em português, com interpretação e telemetria |
| `POST /api/ai/stock-risk/{product_id}` | executar o grafo LangGraph de risco de ruptura |
| `GET /api/llmops/runs` | últimas 100 execuções de IA |
| `GET /api/llmops/runs/{run_id}` | detalhe de uma execução: etapas, ferramentas, decisão, versões, avaliação e feedback |
| `GET /api/llmops/summary` | custo, orçamento, tokens, latência e falhas agregados |
| `GET /api/llmops/prompts` | versões de prompt registradas |
| `POST /api/llmops/feedback` | associar nota e comentário a uma execução |
| `GET /api/relationships` | contatos, interações, notas e follow-ups vinculados a clientes |
| `POST /api/relationships/{contacts,interactions,notes,followups}` | registrar atividades de relacionamento |
| `GET /api/dashboard` | visão consolidada para a interface local |
| `GET /` | dashboard HTML sem build de frontend |

Os payloads exatos e respostas de erro estão na especificação viva em `/docs` e `/openapi.json`.

## Estrutura

```text
app/
  main.py             # composição da API e rotas
  db.py               # esquema e transações SQLite
  config.py           # configuração por ambiente
  seed.py             # cenário local reproduzível
  services.py         # regras de pedidos, IA local e agregação LLMOps
  copilot.py          # roteador de intenções e consultas factuais em allowlist
  providers.py        # contrato AIProvider e adaptador determinístico local
  rag.py              # ingestão, chunking, hashing vectorial, busca e citações
  integrations/       # porta para futuros ERP/CRM e adapter explícito sem integração externa
  auth.py             # autenticação e sessão estritamente para a demo local
  stock_graph.py      # grafo LangGraph e telemetria do risco de estoque
  models.py           # contratos Pydantic
  ui.py               # dashboard local sem toolchain de frontend
tests/                # testes unitários e de integração
docs/
  ARCHITECTURE.md      # componentes, fluxo e decisões
  ROADMAP.md           # trajetória incremental do produto
  OPERATIONS.md        # configuração, probes, backup/restore e diagnóstico
  INTERVIEW_DEMO.md    # roteiro curto e perguntas para entrevistas
```

## Documentação

- [Arquitetura](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [Operações](docs/OPERATIONS.md)
- [Demonstração para entrevistas](docs/INTERVIEW_DEMO.md)

## Estado atual e limitações

### Diagnóstico executivo composto

Perguntas como **“Faça um diagnóstico executivo da empresa, receita, pipeline, estoque e principais riscos”** usam a intenção `executive_diagnosis`. Essa rota tem prioridade sobre termos isolados e reúne, por consultas allowlisted, pedidos/receita, oportunidades/pipeline, produtos/estoque e contas a pagar/receber. A telemetria expõe `routes_consulted` e todas as fontes. Quando `provider=local_llm`, o Gemma recebe esse bloco factual estruturado e apenas o sintetiza; ele não consulta o banco nem amplia as permissões do usuário.

Este é um ERP nativo leve de portfólio, não um sistema contábil/fiscal completo. Não há conciliação bancária, impostos, moeda múltipla, aprovação de compras, pagamentos automáticos nem sincronização externa. As previsões/recomendações são **heurísticas determinísticas, não machine learning**: estoque `<=10`, caixa aberto negativo e maior oportunidade por valor ponderado. Aprovar/rejeitar apenas registra a decisão; nenhuma ação comercial, financeira ou de estoque é executada automaticamente. O roteador do copiloto reconhece palavras-chave e entidades exatas; ainda não compreende paráfrases arbitrárias, períodos temporais, comparações complexas ou perguntas compostas. Identidade/RBAC de produção, multi-tenancy, filas, PostgreSQL, conectores e inferência com modelos externos estão fora deste marco.
