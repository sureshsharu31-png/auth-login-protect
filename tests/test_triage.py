"""Stage 1 checks for POST /triage."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.dependencies import get_triage_service
from app.main import app
from app.schemas import MAX_TRIAGE_TEXT_LENGTH
from app.services.llm import (
    STUB_RESULT,
    UNSURE_RESULT,
    LLMTriageService,
)


def _settings(**overrides) -> Settings:
    values = {
        "supabase_url": "https://test-project.supabase.co",
        "supabase_key": "test-anon-key",
        "llm_stub": True,
        "llm_enabled": False,
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def triage_client(client: TestClient) -> TestClient:
    service = LLMTriageService(_settings(llm_stub=True))
    app.dependency_overrides[get_triage_service] = lambda: service
    return client


def test_valid_input_returns_schema_valid_result(
    triage_client: TestClient,
) -> None:
    response = triage_client.post(
        "/triage", json={"text": "I was charged twice for my subscription."}
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"category", "urgency", "confidence", "reason"}
    assert body["category"] in {"billing", "bug", "feature", "other"}
    assert body["urgency"] in {"low", "normal", "high"}
    assert 0 <= body["confidence"] <= 1
    assert isinstance(body["reason"], str) and body["reason"].strip()


def test_stub_mode_returns_hard_coded_result(triage_client: TestClient) -> None:
    response = triage_client.post(
        "/triage", json={"text": "Please add a dark mode."}
    )
    assert response.status_code == 200
    assert response.json() == {
        "category": STUB_RESULT.category,
        "urgency": STUB_RESULT.urgency,
        "confidence": STUB_RESULT.confidence,
        "reason": STUB_RESULT.reason,
    }


def test_missing_text_returns_400(triage_client: TestClient) -> None:
    response = triage_client.post("/triage", json={})
    assert response.status_code == 400
    body = response.json()
    assert body["error"] == "Field 'text' is required and must be a non-empty string."


def test_missing_body_returns_400(triage_client: TestClient) -> None:
    response = triage_client.post("/triage")
    assert response.status_code == 400
    assert response.json()["error"] == (
        "Field 'text' is required and must be a non-empty string."
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"text": 123},
        {"text": ["hello"]},
        {"text": None},
        {"text": True},
        {"text": {"a": 1}},
    ],
)
def test_non_string_text_returns_400(
    triage_client: TestClient, payload: dict
) -> None:
    response = triage_client.post("/triage", json=payload)
    assert response.status_code == 400
    body = response.json()
    assert body["error"] == "Field 'text' is required and must be a non-empty string."


@pytest.mark.parametrize("text", ["", "   ", "\n\t "])
def test_empty_or_blank_text_returns_400(
    triage_client: TestClient, text: str
) -> None:
    response = triage_client.post("/triage", json={"text": text})
    assert response.status_code == 400
    body = response.json()
    assert body["error"] == "Field 'text' must not be empty or blank."


def test_unknown_field_returns_422(triage_client: TestClient) -> None:
    response = triage_client.post(
        "/triage", json={"text": "A valid message.", "extra": "no"}
    )
    assert response.status_code == 422
    assert response.json()["error"] == "Validation failed"


def test_text_at_limit_is_accepted(triage_client: TestClient) -> None:
    response = triage_client.post(
        "/triage", json={"text": "a" * MAX_TRIAGE_TEXT_LENGTH}
    )
    assert response.status_code == 200


def test_long_text_returns_400_with_field_name(
    triage_client: TestClient,
) -> None:
    response = triage_client.post(
        "/triage", json={"text": "a" * (MAX_TRIAGE_TEXT_LENGTH + 1)}
    )
    assert response.status_code == 400
    body = response.json()
    assert "text" in body["error"]
    assert str(MAX_TRIAGE_TEXT_LENGTH) in body["error"]


def test_service_stub_mode_makes_no_llm_call() -> None:
    service = LLMTriageService(_settings(llm_stub=True, llm_enabled=False))
    assert service.classify("Anything") == STUB_RESULT


def test_service_returns_unsure_when_not_in_stub_mode() -> None:
    service = LLMTriageService(_settings(llm_stub=False, llm_enabled=False))
    assert service.classify("Anything") == UNSURE_RESULT
    assert UNSURE_RESULT.category == "other"
    assert UNSURE_RESULT.confidence < 0.5


def test_triage_needs_no_token(triage_client: TestClient) -> None:
    response = triage_client.post("/triage", json={"text": "Hello there."})
    assert response.status_code == 200
