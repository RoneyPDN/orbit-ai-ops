# Operações locais

Este runbook cobre a demonstração local do Orbit AI Ops. Ele não descreve uma topologia pronta para produção.

## Inicialização e configuração

Pré-requisito: Python 3.11+.

```bash
python -m venv .venv
python -m pip install -e ".[dev]"
python -m app.seed
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

No Windows, ative com `.venv\Scripts\activate`; em macOS/Linux, `source .venv/bin/activate`. O bind em `127.0.0.1` evita exposição acidental na rede. O startup inicializa o esquema e o seed é idempotente.

| Variável | Padrão | Uso |
| --- | --- | --- |
| `ORBIT_DATABASE` | `data/orbit.db` | arquivo SQLite |
| `ORBIT_AI_BUDGET_USD` | `25` | orçamento mensal exibido pelo LLMOps |
| `ORBIT_LOCAL_LLM_URL` | `http://127.0.0.1:11434` | base URL da runtime Ollama |
| `ORBIT_LOCAL_LLM_MODEL` | `gemma4:e2b` | tag exata solicitada na geração |
| `ORBIT_LOCAL_LLM_TIMEOUT` | `60` | timeout HTTP em segundos |

As configurações são lidas no início do processo. Não há segredos externos neste marco.

## Ollama local opcional

O provedor Ollama é opcional e deve apontar para uma runtime já administrada pelo operador. O modelo esperado é `gemma4:e2b`. O Orbit não instala Ollama, não executa download (`ollama pull`) e não requer token ou chave de API.

Procedimento seguro:

1. Mantenha a runtime ligada apenas ao loopback, salvo se houver uma política de rede deliberada.
2. Confirme fora do Orbit que Ollama responde e que a tag exata `gemma4:e2b` aparece entre os modelos locais.
3. Ajuste `ORBIT_LOCAL_LLM_URL`, `ORBIT_LOCAL_LLM_MODEL` e `ORBIT_LOCAL_LLM_TIMEOUT` se necessário e reinicie o processo, pois configurações são lidas no startup.
4. Consulte `GET /api/ai/provider/status`. Verifique separadamente `runtime_available`, `model_available` e `active`.
5. Faça uma consulta em `POST /api/ai/run` com `provider: "local_llm"` e inspecione a run em LLMOps: modelo, latência, tokens reportados, status/erro e custo monetário estimado devem aparecer. O valor padrão `provider: "deterministic"` não chama Ollama.

Se a runtime ou o modelo não estiver disponível, não tente corrigir isso com download automático durante a demo. Use `provider: "deterministic"`: o copiloto factual e o restante do ERP/CRM não dependem do modelo. Uma tentativa `local_llm` com falha retorna erro controlado e registra a run; não há troca silenciosa de provider.

Diagnóstico do adapter:

- runtime inacessível: confira processo Ollama, URL/porta, bind em loopback e timeout; não exponha a porta publicamente como atalho.
- modelo ausente: confira a tag exata `gemma4:e2b`; a instalação/download é uma ação manual fora do Orbit.
- timeout/erro de geração: confira recursos de CPU/GPU/memória e logs da runtime; a execução deve registrar erro e latência. Repita explicitamente com `provider: "deterministic"` se quiser o fallback.
- tokens ausentes: algumas respostas/runtimes podem não fornecer contadores; o Orbit não deve fabricar medição.

O custo monetário estimado é `US$ 0` porque não há cobrança de API local. Compute não é grátis: consumo de CPU/GPU, RAM, energia, depreciação e trabalho operacional ficam fora da contabilidade atual. Uma implantação madura deve coletar métricas do host e definir uma taxa interna para atribuição de custo.

## Operação da base de conhecimento

O índice documental é persistido junto ao SQLite e deve entrar no mesmo procedimento de backup/restore. Ingestão e consulta exigem login; mantenha o bind em loopback e não transforme diretórios de upload em conteúdo estático.

Checklist operacional:

1. Consulte `GET /api/knowledge/status`: o estado esperado deste marco informa `sqlite-persistent-cosine`, `hashing-vector-v1-256`, `orbit-knowledge-v1` e embedding semântico indisponível. Runtime Gemma acessível não implica embedding Ollama disponível.
2. Use o hashing ativo para a demonstração. Não execute download grande como efeito colateral do startup ou da primeira consulta.
3. Como `admin`, ingira somente texto de demonstração não sensível ou arquivos `.txt`/`.md` dentro de `data/knowledge`, limitados a 500 KB. Confira quantidade de chunks e versão do índice retornados.
4. Faça uma consulta documental e confirme citações, documentos/chunks recuperados e scores; uma resposta sem fonte deve ser tratada como não fundamentada.
5. Inspecione o run em LLMOps: rota RAG, fontes, embedding/index version, latência de retrieval e geração, tokens reportados, custo e erro devem ser coerentes.
6. Ao alterar modelo, dimensão, normalização ou chunking, gere uma nova versão de índice. Não misture vetores de configurações incompatíveis.

Diagnóstico:

- **zero resultados:** confirme que documentos foram ingeridos na mesma base, que o índice está ativo e que consulta e chunks usam o mesmo embedding/versionamento;
- **resultados lexicais fracos no hashing:** limite conhecido do baseline; reformule com termos presentes no documento ou configure um embedding local avaliado;
- **embedding Ollama indisponível:** é o estado esperado neste recorte; continue com hashing. A integração de um modelo semântico exige decisão, adapter, configuração e reindexação futuros;
- **citação sem suporte:** marque feedback negativo e preserve o trace para avaliação; não trate fluência do Gemma como evidência de groundedness;
- **documento rejeitado:** confira allowlist de tipo/extensão, tamanho e conteúdo; não desative validações para contornar a falha.

O hashing não consome tokens nem tarifa de API. Ollama local também não possui tarifa de API, mas embedding e geração consomem compute do host. Tokens ausentes não devem ser inventados. Para dados reais, acrescente antivírus, sandbox de parsing, ACL por documento/tenant, criptografia, política de retenção e processo verificável de exclusão/reindexação.

## Probes

- `GET /health`: liveness do processo; retorna status e versão sem autenticação.
- `GET /ready`: executa uma consulta simples no SQLite. Retorna `200`/`ready` quando o banco responde e `503`/`not_ready` em falha. Conectores externos aparecem como `not_required`.

Exemplo:

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/ready
```

Readiness não verifica espaço em disco, integridade completa, latência, escrita nem dependências futuras. Para produção, esses checks devem permanecer rápidos e possuir timeouts.

## Backup e restauração do SQLite

Pare a aplicação ou use a API de backup do SQLite antes de copiar o arquivo. Uma cópia arbitrária durante escrita pode ser inconsistente.

Backup com o CLI SQLite:

```bash
sqlite3 data/orbit.db ".backup 'data/orbit-backup.db'"
sqlite3 data/orbit-backup.db "PRAGMA integrity_check;"
```

Restauração segura:

1. Pare o processo.
2. Preserve o banco atual com outro nome.
3. Copie o backup validado para o caminho definido por `ORBIT_DATABASE`.
4. Inicie o processo e confirme `/ready`, login e contagens do dashboard.

O projeto ainda não possui migrações versionadas, retenção automática, criptografia do banco ou testes automatizados de restore. Para dados reais, use backups cifrados, cópias fora do host, política de retenção e exercícios periódicos de recuperação.

## Observabilidade e diagnóstico

O banco armazena runs, avaliações, feedback, auditoria e decisões. O painel e `/api/llmops/*` expõem custo, tokens, latência e falhas. Heurísticas locais registram custo/tokens zero e seus metadados deixam explícito `ml_model: false`. `/api/audit` é exclusivo de administrador.

Checklist básico:

1. `/health` falha: confira processo, porta e logs do Uvicorn.
2. `/ready` falha: confira `ORBIT_DATABASE`, permissões do diretório, espaço em disco e integridade do SQLite.
3. Login deixa de funcionar após restart: esperado para sessões em memória; autentique novamente.
4. Recomendações não são recriadas: candidatos pendentes com o mesmo título são deduplicados.
5. Custo monetário permanece zero: esperado no modo determinístico e também no Ollama local, que não cobra tarifa de API. Diferencie isso de uso de compute; em chamadas reais, confira modelo, latência, status e tokens reportados.

Não há ainda logs JSON, correlation ID nos logs HTTP, OpenTelemetry, métricas Prometheus ou alertas externos. Os dados persistidos são uma fundação demonstrável, não uma central de observabilidade de produção.

## Deploy e evolução

O deploy suportado neste marco é um único processo local. Um container futuro deve usar imagem Python mínima, usuário não-root, healthcheck em `/health`, readiness em `/ready`, volume persistente para o banco e configuração por ambiente. Não copie o banco demo para a imagem e não publique as credenciais conhecidas.

Antes de exposição pública: trocar SQLite por PostgreSQL conforme concorrência/HA, adotar migrações, identidade corporativa, segredo de sessão, TLS, CSRF/rate limiting, workers, logs estruturados, OpenTelemetry, CI/CD, backups testados e SLOs. Conectores externos continuam opcionais e devem ser adicionados por adapters, sem alterar o núcleo nativo.
