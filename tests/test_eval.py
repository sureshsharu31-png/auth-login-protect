"""Stage 5 checks for the evaluation dataset and evaluation script.

These tests use the dataset file, fake classifiers, and a fake LLM client.
They never call a real provider and need no API key.
"""

import json
from types import SimpleNamespace

import pytest
from openai import OpenAIError

from app.config import Settings
from app.exceptions import TriageRepairFailedError
from app.services.llm import ALLOWED_CATEGORIES, ALLOWED_URGENCIES, TriageResult
from evals import run_eval
from evals.run_eval import (
    CaseResult,
    EvalCase,
    EvalReport,
    live_config_problem,
    load_cases,
    main,
    render_report,
    run_evaluation,
    validate_cases,
)

VALID_JSON = json.dumps(
    {
        "category": "billing",
        "urgency": "high",
        "confidence": 0.95,
        "reason": "The customer reports a duplicate subscription charge.",
    }
)

RAW_INVALID = (
    '{"category": "refund", "urgency": "high", "confidence": 0.5, '
    '"reason": "Not an allowed category."}'
)


def _settings(**overrides) -> Settings:
    values = {
        "supabase_url": "https://test-project.supabase.co",
        "supabase_key": "test-anon-key",
        "llm_base_url": "https://llm.example.com/v1",
        "llm_api_key": "test-llm-key",
        "llm_model": "test-model",
        "llm_stub": False,
        "llm_enabled": True,
    }
    values.update(overrides)
    return Settings(**values)


def _case(
    case_id: str = "case-01",
    expected_category: str = "billing",
    expected_urgency: str = "high",
) -> EvalCase:
    return EvalCase(
        id=case_id,
        message="I was charged twice for my subscription.",
        expected_category=expected_category,
        expected_urgency=expected_urgency,
        explanation="The customer reports a duplicate charge.",
    )


def _result(
    category: str = "billing",
    urgency: str = "high",
    confidence: float = 0.9,
) -> TriageResult:
    return TriageResult(
        category=category,
        urgency=urgency,
        confidence=confidence,
        reason="The customer reports a duplicate charge.",
    )


class ScriptedClient:
    """Fake LLM client that returns preset responses."""

    def __init__(self, responses: list) -> None:
        self._responses = list(responses)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if not self._responses:
            raise AssertionError("Unexpected extra LLM call.")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        message = SimpleNamespace(content=item)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


# --- Dataset loading and structure -----------------------------------------


def test_dataset_loads_with_enough_cases() -> None:
    cases = load_cases()
    assert len(cases) >= 8
    ids = [case.id for case in cases]
    assert len(ids) == len(set(ids))
    for case in cases:
        assert case.id.strip()
        assert case.message.strip()
        assert case.expected_category in ALLOWED_CATEGORIES
        assert case.expected_urgency in ALLOWED_URGENCIES
        assert case.explanation.strip()


def test_dataset_covers_all_categories_and_ambiguous_cases() -> None:
    cases = load_cases()
    assert {case.expected_category for case in cases} == set(ALLOWED_CATEGORIES)
    explanations = " ".join(case.explanation.lower() for case in cases)
    assert "unclear" in explanations
    assert "mixes" in explanations


def test_dataset_file_has_required_keys() -> None:
    data = json.loads(run_eval.CASES_PATH.read_text(encoding="utf-8"))
    assert isinstance(data["dataset"], str) and data["dataset"].strip()
    assert data["prompt_version"] == "triage-v1"
    assert isinstance(data["cases"], list)
    for raw in data["cases"]:
        assert set(raw) == {
            "id",
            "message",
            "expected_category",
            "expected_urgency",
            "explanation",
        }


def _valid_dataset() -> dict:
    return {
        "dataset": "test-dataset",
        "prompt_version": "triage-v1",
        "cases": [
            {
                "id": "case-01",
                "message": "I was charged twice for my subscription.",
                "expected_category": "billing",
                "expected_urgency": "high",
                "explanation": "A duplicate charge is a billing issue.",
            }
        ],
    }


def test_validate_cases_accepts_valid_structure() -> None:
    cases = validate_cases(_valid_dataset())
    assert len(cases) == 1
    assert cases[0].id == "case-01"
    assert cases[0].expected_category == "billing"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda data: [],
        lambda data: {**data, "cases": []},
        lambda data: {**data, "cases": "not-a-list"},
        lambda data: {**data, "dataset": ""},
        lambda data: {**data, "prompt_version": "triage-v99"},
        lambda data: {**data, "cases": [{**_valid_dataset()["cases"][0], "id": ""}]},
        lambda data: {
            **data,
            "cases": [{**_valid_dataset()["cases"][0], "expected_category": "refund"}],
        },
        lambda data: {
            **data,
            "cases": [{**_valid_dataset()["cases"][0], "expected_urgency": "urgent"}],
        },
        lambda data: {
            **data,
            "cases": [{**_valid_dataset()["cases"][0], "extra": "no"}],
        },
        lambda data: {
            **data,
            "cases": [
                {k: v for k, v in _valid_dataset()["cases"][0].items() if k != "message"}
            ],
        },
        lambda data: {
            **data,
            "cases": [
                _valid_dataset()["cases"][0],
                {**_valid_dataset()["cases"][0], "message": "Another message."},
            ],
        },
    ],
)
def test_validate_cases_rejects_bad_structure(mutate) -> None:
    with pytest.raises(ValueError):
        validate_cases(mutate(_valid_dataset()))


# --- Scoring and report -----------------------------------------------------


def test_score_calculation_with_correct_and_incorrect_predictions() -> None:
    cases = [
        _case("case-01", "billing", "high"),
        _case("case-02", "bug", "normal"),
        _case("case-03", "feature", "low"),
        _case("case-04", "other", "normal"),
    ]
    answers = iter(
        [
            _result("billing", "high"),
            _result("billing", "normal"),  # Wrong category.
            _result("feature", "low"),
            _result("other", "normal"),
        ]
    )

    report = run_evaluation(cases, lambda text: next(answers))

    assert report.total == 4
    assert report.correct_count == 3
    assert report.incorrect_count == 1
    assert report.accuracy == pytest.approx(0.75)
    assert report.results[1].correct is False
    assert report.results[1].case.id == "case-02"
    assert report.results[1].actual.category == "billing"


def test_render_report_shows_failures_expected_actual_and_score() -> None:
    report = EvalReport(
        results=[
            CaseResult(
                case=_case("case-01", "billing", "high"),
                actual=_result("billing", "high", 0.92),
                error=None,
                correct=True,
            ),
            CaseResult(
                case=_case("case-02", "bug", "normal"),
                actual=_result("billing", "high", 0.55),
                error=None,
                correct=False,
            ),
        ]
    )

    output = render_report(
        report,
        model="test-model",
        evaluation_date="2027-01-02",
    )

    assert "not mocked tests" in output
    assert "2027-01-02" in output
    assert "Prompt version: triage-v1" in output
    assert "[PASS] case-01" in output
    assert "[FAIL] case-02: expected category=bug, actual category=billing" in output
    assert "expected urgency=normal" in output
    assert "actual urgency=high" in output
    assert "Total cases: 2" in output
    assert "Category accuracy: 50.00% (1/2)" in output


def test_provider_errors_are_recorded_without_stopping_the_run() -> None:
    cases = [
        _case("case-01", "billing", "high"),
        _case("case-02", "bug", "normal"),
        _case("case-03", "feature", "low"),
    ]
    calls = 0

    def classify(text: str) -> TriageResult:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TriageRepairFailedError()
        if calls == 2:
            raise OpenAIError("provider is down")
        return _result("feature", "low")

    report = run_evaluation(cases, classify)

    assert report.total == 3
    assert report.correct_count == 1
    assert report.incorrect_count == 2
    first, second, third = report.results
    assert first.actual is None
    assert first.error == "invalid model output after one repair attempt (HTTP 422)"
    assert second.actual is None
    assert second.error == "provider error (OpenAIError)"
    assert third.correct is True


def test_invalid_model_output_uses_existing_repair_and_records_failure(
    tmp_path,
) -> None:
    client = ScriptedClient([RAW_INVALID, RAW_INVALID])
    service = run_eval.LLMTriageService(
        _settings(),
        client=client,
        quarantine_path=tmp_path / "quarantine.jsonl",
        sleep=lambda _: None,
    )

    report = run_evaluation([_case()], service.classify)

    # One initial call plus exactly one repair call, made by the service.
    assert len(client.calls) == 2
    assert report.correct_count == 0
    result = report.results[0]
    assert result.actual is None
    assert result.error is not None and "repair" in result.error


def test_provider_failure_on_first_call_returns_safe_result() -> None:
    client = ScriptedClient([OpenAIError("provider is down")])
    service = run_eval.LLMTriageService(
        _settings(),
        client=client,
        sleep=lambda _: None,
    )

    report = run_evaluation([_case()], service.classify)

    assert len(client.calls) == 1
    assert report.correct_count == 0
    result = report.results[0]
    assert result.error is None
    assert result.actual is not None
    assert result.actual.category == "other"


# --- Script configuration and main -----------------------------------------


def test_live_config_problem_reports_stub_kill_switch_and_missing_values() -> None:
    assert "LLM_STUB" in live_config_problem(_settings(llm_stub=True))
    assert "LLM_ENABLED" in live_config_problem(_settings(llm_enabled=False))
    assert "LLM_API_KEY" in live_config_problem(_settings(llm_api_key=""))
    assert "LLM_MODEL" in live_config_problem(_settings(llm_model=""))
    assert live_config_problem(_settings()) is None


@pytest.mark.parametrize(
    ("overrides", "expected_text"),
    [
        ({"llm_stub": True}, "LLM_STUB=true"),
        ({"llm_enabled": False}, "LLM_ENABLED=false"),
    ],
)
def test_main_refuses_live_run_when_calls_are_off(
    monkeypatch, capsys, overrides: dict, expected_text: str
) -> None:
    monkeypatch.setattr(
        run_eval, "get_settings", lambda: _settings(**overrides)
    )

    exit_code = main([])

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "Live evaluation cannot run" in output
    assert expected_text in output


def test_main_runs_dataset_with_injected_fake_service(monkeypatch, capsys) -> None:
    cases = load_cases()
    expected_other = sum(1 for case in cases if case.expected_category == "other")

    class FakeService:
        def __init__(self, settings: Settings) -> None:
            self.settings = settings

        def classify(self, text: str) -> TriageResult:
            return _result("other", "normal", 0.2)

    monkeypatch.setattr(run_eval, "LLMTriageService", FakeService)
    monkeypatch.setattr(run_eval, "get_settings", lambda: _settings())

    exit_code = main([])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "not mocked tests" in output
    assert f"Total cases: {len(cases)}" in output
    assert f"Correct predictions: {expected_other}" in output
    assert "Category accuracy:" in output
    assert "test-llm-key" not in output
