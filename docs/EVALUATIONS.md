# Avaliações de IA

O Orbit trata a qualidade como um requisito verificável. Esta primeira suíte mede
o comportamento do copiloto factual determinístico em cenários dourados,
versionados no código e executáveis offline.

## Suite atual: `copilot-golden-v1`

A suíte cobre:

- visão operacional;
- receita;
- estoque;
- pipeline;
- diagnóstico executivo composto;
- pedido fora do escopo, que deve receber uma resposta segura de reformulação.

Cada caso verifica três propriedades:

1. **acerto de rota** — a intenção escolhida é a esperada;
2. **contrato factual** — a resposta contém os termos essenciais do cenário;
3. **segurança de escopo** — a resposta fora de escopo não inventa dados de negócio.

Execute os testes:

```bash
python -m pytest -q
```

Com a aplicação autenticada, consulte:

```text
GET /api/evaluations/copilot
```

O endpoint retorna somente métricas medidas da execução: total de casos,
aprovados, taxa de aprovação, acurácia de rota e taxa de contrato da resposta.

## Limites honestos

Esta versão não mede equivalência semântica, qualidade de geração local,
recall@k/MRR do RAG nem groundedness de um LLM. Essas medidas exigem datasets
dourados próprios para documentos e respostas avaliadas. Elas são o próximo
incremento planejado; não devem ser inferidas da taxa desta suíte.
