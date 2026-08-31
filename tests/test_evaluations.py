from app.evaluations import COPILOT_CASES, run_copilot_evaluation


def test_golden_suite_covers_supported_and_unsupported_copilot_paths():
    intents = {case.expected_intent for case in COPILOT_CASES}

    assert "executive_diagnosis" in intents
    assert "unsupported" in intents
    assert len(COPILOT_CASES) >= 6


def test_golden_suite_reports_reproducible_measured_metrics(client):
    report = run_copilot_evaluation()

    assert report["suite"] == "copilot-golden-v1"
    assert report["provider"] == "deterministic"
    assert report["summary"]["total_cases"] == len(COPILOT_CASES)
    assert report["summary"]["passed_cases"] == len(COPILOT_CASES)
    assert report["summary"]["route_accuracy"] == 1.0
    assert report["summary"]["answer_contract_rate"] == 1.0
    assert all(case["passed"] for case in report["cases"])


def test_evaluation_report_endpoint_is_available_to_authenticated_users(client):
    response = client.get("/api/evaluations/copilot")

    assert response.status_code == 200
    payload = response.json()
    assert payload["suite"] == "copilot-golden-v1"
    assert payload["summary"]["pass_rate"] == 1.0
