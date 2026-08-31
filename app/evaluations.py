"""Offline, deterministic evaluation suite for the Orbit factual copilot.

The suite is deliberately provider-independent: it evaluates routing and the
factual answer contract without requiring Ollama, credentials, or paid APIs.
"""
from dataclasses import dataclass

from app.copilot import answer_question


@dataclass(frozen=True)
class EvaluationCase:
    id: str
    question: str
    expected_intent: str
    required_terms: tuple[str, ...] = ()
    forbidden_terms: tuple[str, ...] = ()


COPILOT_CASES: tuple[EvaluationCase, ...] = (
    EvaluationCase(
        "overview_pt_br",
        "Qual é a situação da operação?",
        "business_overview",
        ("clientes", "receita", "estoque"),
    ),
    EvaluationCase(
        "revenue_pt_br",
        "Qual é a receita?",
        "revenue_summary",
        ("receita registrada", "ticket médio"),
    ),
    EvaluationCase(
        "stock_pt_br",
        "Quais produtos estão com estoque baixo?",
        "stock_status",
        ("estoque total",),
    ),
    EvaluationCase(
        "pipeline_pt_br",
        "Como está o pipeline comercial?",
        "opportunity_pipeline",
        ("pipeline", "ponderado"),
    ),
    EvaluationCase(
        "executive_diagnosis_pt_br",
        "Faça um diagnóstico executivo da empresa: receita, pipeline, estoque e caixa.",
        "executive_diagnosis",
        ("diagnóstico executivo", "receita", "pipeline", "caixa"),
    ),
    EvaluationCase(
        "unsupported_is_safe",
        "Me conte uma piada sobre foguetes.",
        "unsupported",
        ("ainda não reconheço",),
        ("receita registrada", "catálogo:"),
    ),
)


def _contains_all(text: str, terms: tuple[str, ...]) -> bool:
    normalized = text.casefold()
    return all(term.casefold() in normalized for term in terms)


def _contains_none(text: str, terms: tuple[str, ...]) -> bool:
    normalized = text.casefold()
    return not any(term.casefold() in normalized for term in terms)


def run_copilot_evaluation() -> dict:
    """Run the versioned golden set and return only measured, reproducible data."""
    results: list[dict] = []

    for case in COPILOT_CASES:
        response = answer_question(case.question)
        answer = response["answer"]
        route_correct = response["intent"] == case.expected_intent
        required_terms_present = _contains_all(answer, case.required_terms)
        forbidden_terms_absent = _contains_none(answer, case.forbidden_terms)
        passed = route_correct and required_terms_present and forbidden_terms_absent
        results.append(
            {
                "id": case.id,
                "question": case.question,
                "expected_intent": case.expected_intent,
                "actual_intent": response["intent"],
                "route_correct": route_correct,
                "required_terms_present": required_terms_present,
                "forbidden_terms_absent": forbidden_terms_absent,
                "passed": passed,
            }
        )

    total = len(results)
    passed = sum(item["passed"] for item in results)
    route_correct = sum(item["route_correct"] for item in results)
    grounded_contract = sum(
        item["required_terms_present"] and item["forbidden_terms_absent"]
        for item in results
    )

    return {
        "suite": "copilot-golden-v1",
        "provider": "deterministic",
        "cases": results,
        "summary": {
            "total_cases": total,
            "passed_cases": passed,
            "pass_rate": passed / total if total else 0,
            "route_accuracy": route_correct / total if total else 0,
            "answer_contract_rate": grounded_contract / total if total else 0,
        },
        "limitations": [
            "This suite measures the deterministic copilot only.",
            "RAG retrieval quality and local-LLM groundedness require separate datasets and evaluators.",
            "The result is not a production benchmark or a substitute for human review.",
        ],
    }
