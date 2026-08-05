# Arquitetura

> O roteador possui uma rota composta `executive_diagnosis` anterior às rotas de domínio único. Ela compõe `revenue_summary`, `opportunity_pipeline`, `stock_status` e `cashflow_risk`, preserva SQL parametrizado/allowlisted e entrega ao provedor local um único contexto fundamentado. `routes_consulted`, fontes e ferramentas ficam persistidos no run de LLMOps.

## Objetivos

O Orbit AI Ops foi desenhado para responder a duas perguntas de engenharia:

1. Como construir um produto empresarial útil sem transformar a IA em um chatbot isolado?
2. Como tratar qualidade, custo, latência e rastreabilidade da IA como requisitos de produto desde a primeira versão?

O primeiro marco adota um monólito modular. Essa escolha mantém domínio, grafo e telemetria em um processo simples de executar, mas preserva limites que permitem extrair workers ou serviços quando volume e isolamento justificarem isso.

## Visão de componentes

```mermaid
flowchart LR
    C["Cliente da API / OpenAPI"] --> A["FastAPI"]
    A --> D["Serviços de domínio"]
    D --> DB[("SQLite")]
    A --> C1["Copiloto determinístico"]
    C1 --> R1["Roteador de intenções allowlist"]
    R1 --> D
    C1 --> O["Telemetria por consulta"]
    A --> G["Grafo LangGraph: risco de estoque"]
    G --> T1["Ferramenta: consultar estoque"]
    G --> T2["Ferramenta: consultar vendas/pedidos"]
    T1 --> DB
    T2 --> DB
    G --> R["Recomendação determinística"]
    G --> O2["Telemetria pós-execução"]
    O --> DB
    O2 --> DB
    A --> Q["Consultas de observabilidade"]
    Q --> DB
    A --> E["ERP nativo: compras e financeiro"]
    E --> DB
    A --> P["Porta BusinessSystemAdapter"]
    P --> N["NoExternalAdapter: não configurado"]
    A --> Z["RBAC + auditoria"]
    A --> H["Heurísticas empresariais"]
    H --> V["Fila de aprovação humana"]
    H --> O
    V --> O
    Z --> DB
    H --> DB
    V --> DB
```

### Camada HTTP

FastAPI concentra validação de contrato, serialização e documentação OpenAPI. Rotas delegam regras para funções de domínio/orquestração; SQL e detalhes do grafo não devem vazar para os contratos públicos.

O dashboard é HTML/CSS/JavaScript servido pelo mesmo processo. Ele é autocontido, responsivo e não carrega fontes, bibliotecas ou assets de CDN, preservando a promessa de demo offline e evitando uma toolchain frontend no primeiro marco. A navegação organiza a experiência em visão geral, copiloto, relacionamento e LLMOps; a API continua sendo a fonte de dados. O trade-off é que componentização, acessibilidade automatizada e testes de UI precisarão evoluir antes de uma interface de produção.

### Domínio empresarial

- **Customer:** organização ou pessoa atendida, incluindo segmentação.
- **Opportunity:** negociação vinculada a um cliente, com estágio, valor e probabilidade.
- **Product:** SKU, preço e estoque disponível.
- **Order / Order item:** evento comercial que liga cliente, produto, quantidade e preço praticado.
- **Relacionamento:** contatos por cliente, interações por canal, notas e follow-ups com prazo/status preservam o contexto comercial no próprio produto.
- **Supplier / Purchase order:** fornecedor e compra recebida, com itens, custo praticado e reposição transacional do estoque.
- **Accounts payable / receivable:** títulos com vencimento e estado; compras originam pagáveis e vendas originam recebíveis, sem impedir lançamentos avulsos.
- **Financial overview:** projeção e realizado derivados do ledger interno, com linha do tempo de entradas e saídas.

Os módulos são nativos. Um futuro conector de ERP/CRM deve traduzir dados externos para esses conceitos por meio de portas de integração, sem tornar o fornecedor externo o centro do modelo.

### Consistência de operações e finanças

`create_order` valida cliente, produtos e disponibilidade; então grava pedido/itens, baixa estoque e cria a conta a receber na mesma transação SQLite. `create_purchase` valida fornecedor ativo e produtos; então grava compra/itens, incrementa estoque e cria a conta a pagar na mesma transação. Uma falha reverte o conjunto, evitando que estoque e financeiro divirjam nesse recorte.

`financial_overview` não consulta banco ou ERP externo. Ele agrega os títulos locais: estados `open`/`overdue` compõem os valores em aberto; `paid` e `received`, os realizados. O saldo projetado é recebíveis abertos menos pagáveis abertos, e a timeline une vencimentos como `inflow`/`outflow`. A resposta declara `source: native_internal_ledger` para tornar a procedência inequívoca.

## Porta de integração futura

`app/integrations/contracts.py` mantém integrações nas bordas. O protocolo `BusinessSystemAdapter` define `pull_customers`, `pull_products`, `push_orders` e `health`, retornando um `SyncResult` uniforme. O núcleo não depende de implementação de fornecedor.

Neste marco, somente `NoExternalAdapter` existe. Seu health retorna `configured: false`, e tentativas conceituais de sync retornam `not_configured`, com zero registros lidos/escritos. Isso é uma declaração explícita de ausência de integração, não um mock apresentado como conector real.

Para adicionar um ERP/CRM real, um adapter deverá cuidar de autenticação/segredos, mapeamento de IDs, cursores, idempotência, deduplicação, retries, rate limits e resolução de conflitos. A escolha e configuração do adapter ficarão na composição da aplicação; regras de estoque, compras, vendas e financeiro permanecem no domínio nativo.

### Persistência

SQLite oferece um artefato local único e transações ACID. Chaves estrangeiras, unicidade e checks ficam no esquema, complementando a validação da API. O acesso centralizado e consultas parametrizadas reduzem o acoplamento a detalhes do driver.

O banco também armazena os objetos operacionais de IA:

- `prompt_versions`: identidade, versão, template e estado do prompt;
- `ai_runs`: trace, caso de uso, modelo, prompt, tokens, custo, latência, status, erro, ferramentas e saída;
- `evaluations`: métrica, score, avaliador e observações ligados a uma execução;
- `feedback`: nota e comentário humano ligados a uma execução.

Em produção, dados de domínio podem migrar para PostgreSQL e traces de alto volume para um backend de observabilidade. O contrato conceitual permanece o mesmo.

## Copiloto factual determinístico

O copiloto é uma camada de consulta sobre o domínio, não um gerador de SQL nem um agente com permissão de escrita. O fluxo local é:

```mermaid
flowchart LR
    Q["Pergunta em português"] --> N["Normalizar texto"]
    N --> I["Detectar intenção"]
    I --> A{"Rota permitida?"}
    A -->|sim| E["Reconhecer nome, e-mail ou SKU"]
    E --> S["Executar consulta predefinida e parametrizada"]
    S --> F["Formatar resposta factual"]
    A -->|não| U["Pedir reformulação"]
    F --> T["Persistir trace e avaliação"]
    U --> T
```

A allowlist cobre `business_overview`, `customer_summary`, `opportunity_pipeline`, `product_catalog`, `stock_status`, `orders_summary` e `revenue_summary`. A ordem das regras prioriza conceitos específicos (como estoque e receita) antes de termos mais amplos. O reconhecimento de entidade compara nomes, e-mails e SKUs conhecidos após normalização; ele não tenta extrair identificadores arbitrários.

As fontes e filtros de cada rota são definidos em código. Texto do usuário nunca é concatenado a uma query. Os poucos trechos dinâmicos de SQL são escolhidos internamente pela rota, e valores de entidade usam placeholders `?`. Além de reduzir risco de injeção, esse desenho permite testar respostas e permissões por intenção. Uma evolução com LLM deve preservar a allowlist de ferramentas: o modelo pode classificar/estruturar a solicitação e redigir a resposta, mas não deve receber acesso SQL irrestrito.

O contrato `AIProvider` é a fronteira para um modelo real. O adaptador futuro deve retornar texto, tokens, custo e identidade/versão do modelo. No modo atual, a interpretação e a resposta são totalmente locais; por isso tokens e custo são zero. LangGraph não participa desse caminho: permanece isolado no caso de risco de estoque, onde um grafo com estado agrega valor demonstrável.

## Provedor local opcional

`AIProvider` permanece uma porta da camada de IA, e não uma dependência do domínio. O adaptador Ollama fala com a API HTTP de uma runtime local e é configurado explicitamente para `gemma4:e2b`; ele não gerencia a instalação da runtime nem o ciclo de vida/download do modelo.

```mermaid
flowchart LR
    U["Consulta do usuário"] --> C["Copiloto"]
    C --> F["Consultas factuais allowlist"]
    F --> DB[("SQLite")]
    C --> S{"Ollama opt-in e pronto?"}
    S -->|sim| P["OllamaProvider"]
    P --> O["Runtime Ollama local / gemma4:e2b"]
    S -->|não| D["Modo determinístico selecionável"]
    O --> T["Recorder LLMOps"]
    D --> T
```

`GET /api/ai/provider/status` separa alcance da runtime e disponibilidade do modelo para evitar uma falsa indicação de capacidade. Em `POST /api/ai/run`, o chamador seleciona `deterministic` (padrão) ou `local_llm`. A falha do adapter é contida e registrada, retornando erro controlado; ela não troca silenciosamente a resposta. O caminho determinístico continua funcional para uma repetição explícita e segue sendo a fonte dos fatos empresariais. O modelo não recebe acesso SQL irrestrito nem substitui as regras do domínio. LangGraph permanece isolado no fluxo de risco de estoque.

Quando há inferência, o recorder persiste identidade do provedor/modelo, latência de ponta a ponta, sucesso ou erro e contagens de entrada/saída reportadas pela runtime. Valores ausentes não são estimados como se fossem medidos. O custo monetário local é registrado como zero por não haver cobrança de API, acompanhado da ressalva de que custo de CPU/GPU, memória, energia e operação do host existe e ainda não é atribuído por execução.

Essa fronteira permite substituir Ollama por outro adapter sem acoplar CRM/ERP, roteamento factual ou observabilidade ao fornecedor. Para produção ainda seriam necessários pooling, limites de concorrência, retry seletivo, circuit breaker, proteção contra prompt injection, política de dados e métricas de recursos do host.

## Grafo LangGraph de risco de estoque

LangGraph é usado como mecanismo de execução, não apenas como dependência. O caso de uso recebe um produto e mantém um estado compartilhado durante toda a análise. As etapas consultam ferramentas, derivam sinais e tomam uma decisão explicitamente rastreável.

```mermaid
stateDiagram-v2
    [*] --> LoadContext
    LoadContext --> AssessRisk: produto encontrado
    LoadContext --> NotFound: produto ausente
    AssessRisk --> Recommend: risco alto ou médio
    AssessRisk --> Healthy: risco baixo
    Recommend --> [*]
    Healthy --> [*]
    NotFound --> [*]
```

Estado conceitual do fluxo:

| Campo | Papel |
| --- | --- |
| `product_id` | entrada e correlação com o domínio |
| `product` | catálogo e estoque atual |
| `units_sold` / `demand_signal` | demanda derivada de itens de pedidos |
| `risk_level` | decisão normalizada do grafo |
| `recommendation` | ação empresarial sugerida |
| `tools_used` | trilha das ferramentas acionadas |
| `error` | falha controlada, quando houver |

A implementação compila `load_context → assess_risk` e usa uma aresta condicional para `recommend` ou `healthy`. `load_context` executa as ferramentas lógicas `inventory.read` e `sales.aggregate`; o caminho escolhido aparece na resposta. Após `graph.invoke`, o invólucro mede latência e persiste execução e avaliação. Essa separação garante que inclusive falhas fora dos nós possam integrar a trilha operacional, sem fingir que persistência é uma decisão do grafo.

A recomendação local determinística é intencional no marco inicial: permite testes repetíveis, custo zero e demonstração offline. A fronteira de geração poderá receber um LLM real depois; o identificador de modelo e a versão já fazem parte da telemetria.

## LLMOps e observabilidade

Cada execução recebe `run_id` e `trace_id`. O recorder mede o tempo de ponta a ponta e persiste:

- caso de uso;
- provedor, nome e versão do modelo;
- nome e versão do prompt;
- tokens de entrada e saída;
- custo estimado em USD;
- latência em milissegundos;
- sucesso ou falha e tipo de erro;
- ferramentas utilizadas;
- saída produzida.

Para o copiloto, `tools_json` guarda também a estrutura de execução: etapas (`normalize`, `route_intent`, `query_allowlist`, `format_answer`), intenção, rota, tabelas-fontes, entidades reconhecidas, decisão e ferramentas lógicas `database.<fonte>.read`. A avaliação automática `route_supported` distingue uma resposta factual de um pedido de reformulação. Isso cria uma base para medir cobertura de intenções, perguntas não suportadas e regressões antes de trocar o interpretador local por um modelo.

Avaliações e feedback não são campos soltos na recomendação: são entidades ligadas ao `run_id`. Isso permite comparar versões de prompt/modelo, separar qualidade online e offline e construir regressões por caso de uso.

O orçamento mensal configurável cria a base para alertas. Neste marco, custo é estimado e consultável; a evolução prevista adiciona limiares, alertas e políticas (avisar, degradar para modelo mais barato ou bloquear usos não críticos).

### Métricas-alvo

| Dimensão | Exemplos |
| --- | --- |
| Confiabilidade | taxa de sucesso, falhas por tipo, timeout |
| Desempenho | p50/p95 de latência, tempo por nó |
| Economia | custo por execução, por caso de uso e por período |
| Qualidade | score médio por métrica, regressão por versão, feedback humano |
| Comportamento | frequência e falha de ferramentas, distribuição de níveis de risco |

## Versionamento

Prompts possuem nome e versão independentes do código. A execução grava a versão efetivamente utilizada, assim como a identidade do modelo. O próximo passo é transformar promoção de versões em um fluxo explícito (`draft` → `candidate` → `active` → `retired`) e executar um conjunto de avaliações antes da promoção.

## Segurança e operação

O marco não contém segredos de serviços externos e não faz chamadas externas. Entradas são validadas, o copiloto só acessa rotas de leitura em allowlist, filtros usam queries parametrizadas e erros do fluxo são registrados sem expor stack traces no contrato HTTP.

A UI/API usa um login local de demonstração. A senha persistida usa PBKDF2-HMAC-SHA256 com salt e comparação constante; o token opaco fica em cookie `HttpOnly` e `SameSite=Strict`. O RBAC possui dois papéis: `admin` controla mutações de fornecedores, compras e financeiro, além da consulta de auditoria; `admin` e `operations` podem atualizar e decidir recomendações. Dependências explícitas nas rotas retornam `403` quando o papel não é permitido.

O middleware grava em `audit_log` toda requisição autenticada `POST`, `PUT`, `PATCH` ou `DELETE` sob `/api/`, exceto autenticação, incluindo ator, método, recurso, status HTTP, detalhes estruturados e timestamp. A leitura das últimas 200 entradas é restrita a `admin`. A decisão de recomendação também gera uma execução observável com provedor `human`.

Sessões ainda vivem apenas na memória do processo, as credenciais iniciais são públicas no README e os papéis não substituem um provedor de identidade nem autorização multiempresa. A auditoria não é append-only/imutável e não possui política de retenção ou exportação. Antes de uso real são necessários OIDC/OAuth2 ou identidade corporativa, sessões compartilhadas/revogáveis, autorização por tenant e recurso, CSRF conforme o modelo de ameaça, rate limiting, gestão de segredos e proteção/retention de PII.

`/health` é um liveness simples, enquanto `/ready` valida uma consulta no banco e declara conectores externos como `not_required`. Detalhes de execução, backup e recuperação estão em [OPERATIONS.md](OPERATIONS.md).

## Inteligência transparente e aprovação humana

`generate_recommendations` consulta exclusivamente dados internos e aplica três políticas reproduzíveis:

| Categoria | Regra atual | Resultado sugerido |
| --- | --- | --- |
| Estoque | produto com estoque `<=10`; severidade alta em `<=3` | revisar compra do produto |
| Caixa | recebíveis abertos menos pagáveis abertos abaixo de zero | revisar agenda de caixa |
| Próxima melhor ação | oportunidade aberta de maior `valor × probabilidade` | criar follow-up comercial |

Essas políticas são **heurísticas, não modelos de machine learning**. Não há treino, inferência probabilística, validação temporal nem alegação de previsão estatística. O retorno declara `method: deterministic_heuristics_not_ml`, e a execução LLMOps registra `heuristic: true`, `ml_model: false`, ferramentas, etapas, latência, tokens/custo zero e avaliação `rule_executed`.

Novos candidatos entram em `recommendations` como `pending`, com deduplicação por título enquanto pendentes. Um usuário autorizado pode registrar `approved` ou `rejected`; a decisão armazena usuário e data, aparece na auditoria e cria uma run de decisão. Por desenho seguro, `business_action_executed` permanece `false`: aprovação não cria compra, follow-up nem lançamento financeiro. Uma evolução deverá separar aprovação de execução, validar novamente pré-condições, exigir idempotência e oferecer rollback.

## RAG: fronteira documental separada

A camada de conhecimento não replica o modelo relacional de negócio. CRM/ERP responde a fatos transacionais por SQL parametrizado e allowlisted; RAG responde a perguntas sobre texto não estruturado por recuperação de chunks. O roteador pode escolher uma dessas fronteiras, mas preserva a proveniência na resposta e no trace.

```mermaid
flowchart LR
    U["Documento autorizado"] --> I["validação e ingestão"]
    I --> C["chunking com sobreposição"]
    C --> E{"embedding disponível"}
    E -->|"futuro: Ollama pronto"| OE["embedding Ollama local planejado"]
    E -->|"estado atual"| HE["hashing-vector-v1-256"]
    OE -.-> V["SQLite: documentos, chunks e vetores"]
    HE --> V
    Q["Pergunta documental"] --> QE["embedding da consulta"]
    QE --> K["similaridade e top-k"]
    V --> K
    K --> X["contexto limitado + citações"]
    X --> G["resposta determinística ou Gemma opt-in"]
    K --> T["trace LLMOps"]
    G --> T
```

O vector store usa o mesmo SQLite por pragmatismo operacional, mas tabelas e o serviço `app/rag.py` são separados do domínio transacional. Vetores incluem versão do embedding e do índice; mudar dimensão ou estratégia exige reindexação. O estado atual usa `hashing-vector-v1-256` e `orbit-knowledge-v1`: um baseline offline reproduzível, não uma alegação de ML. Um embedding Ollama é evolução planejada e está explicitamente indisponível agora; a ausência não dispara download automático.

Na recuperação, apenas os top-k chunks autorizados entram no contexto, cada qual com identidade de documento/chunk e fonte citável. O modelo de geração recebe instrução para usar somente esse contexto. Isso reduz alucinação, mas não a elimina; avaliações de retrieval, groundedness e correção das citações continuam necessárias.

RBAC reserva `POST /api/knowledge/documents` ao `admin`; listagem e consulta filtram `access_role`. Arquivos ficam confinados a `data/knowledge`, apenas `.txt`/`.md` e até 500 KB; a implementação não cria uma rota pública para documentos. Para produção seriam necessárias ACL por documento e tenant, varredura antimalware, parsing isolado, criptografia, retenção, remoção verificável e defesas adicionais contra conteúdo malicioso/prompt injection.

## Decisões e trade-offs

| Decisão | Benefício agora | Gatilho de evolução |
| --- | --- | --- |
| Monólito modular | setup simples e transações locais | equipes/escala exigirem deploy independente |
| SQLite | zero infraestrutura | concorrência, HA ou volume de produção |
| Recomendação determinística | offline, barata e testável | ganho de qualidade comprovado com LLM |
| Telemetria no banco da aplicação | demonstração integrada | retenção/volume exigirem stack dedicada |
| API-first | contrato verificável e automação fácil | UI passa a ser necessária para usuários finais |
| Ledger financeiro nativo simples | demonstra fluxo venda/compra/caixa sem ERP | requisitos fiscais, bancários ou multi-moeda |
| Porta de integração com adapter nulo | fronteira verificável sem credenciais ou falsa integração | primeiro sistema externo priorizado |
| Vector store no SQLite | persistência local sem novo serviço | escala, concorrência ou ANN exigirem banco vetorial dedicado |
| Hashing como embedding fallback | demo offline reproduzível | modelo local de embedding aprovado e ganho medido em retrieval |
