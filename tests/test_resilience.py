"""Stage 4 checks for timeout, retries, usage logging and the kill switch."""

import json
import logging
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import (
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    PermissionDeniedError,
    RateLimitError,
)
from pydantic import ValidationError

from app.config import Settings
from app.dependencies import get_triage_service
from app.exceptions import TriageRepairFailedError
from app.main import app
from app.services import llm
from app.services.llm import UNSURE_RESULT, LLMTriageService

VALID_JSON = json.dumps(
    {
        "category": "billing",
        "urgency": "high",
        "confidence": 0.95,
        "reason": "The customer reports a duplicate subscription charge.",
    }
)

RAW_MARKER = "RAW_MODEL_OUTPUT_SHOULD_NOT_LEAK"
RAW_INVALID = (
    '{"category": "refund", "urgency": "high", "confidence": 0.5, '
    '"reason": "' + RAW_MARKER + '"}'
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


def _request():
    return httpx.Request("POST", "https://llm.example.com/v1/chat/completions")


def _status_error(error_type, status: int, headers: dict | None = None):
    response = httpx.Response(status, headers=headers or {}, request=_request())
    return error_type("provider error", response=response, body=None)


def _timeout_error() -> APITimeoutError:
    return APITimeoutError(request=_request())


def _rate_limit_error(retry_after: str | None = None) -> RateLimitError:
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    return _status_error(RateLimitError, 429, headers)


def _server_error(status: int = 503) -> InternalServerError:
    return _status_error(InternalServerError, status)


class ScriptedClient:
    """Fake LLM client that returns preset responses or raises preset errors."""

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
        content, usage = item if isinstance(item, tuple) else (item, None)
        message = SimpleNamespace(content=content)
        response = SimpleNamespace(choices=[SimpleNamespace(message=message)])
        if usage is not None:
            response.usage = usage
        return response


def _service(
    responses: list, tmp_path, **setting_overrides
) -> tuple[LLMTriageService, ScriptedClient, list[float], object]:
    client = ScriptedClient(responses)
    sleeps: list[float] = []
    path = tmp_path / "logs" / "quarantine.jsonl"
    service = LLMTriageService(
        _settings(**setting_overrides),
        client=client,
        quarantine_path=path,
        sleep=sleeps.append,
    )
    return service, client, sleeps, path


def _usage_records(caplog) -> list[dict]:
    records = []
    for record in caplog.records:
        if record.name != "app.services.llm":
            continue
        try:
            payload = json.loads(record.getMessage())
        except (TypeError, ValueError):
            continue
        if isinstance(payload, dict) and payload.get("event") == "llm_call":
            records.append(payload)
    return records


# --- Timeout configuration --------------------------------------------------


def test_default_timeout_is_30_seconds() -> None:
    settings = _settings()
    assert settings.llm_timeout_seconds == 30.0
    assert llm.REQUEST_TIMEOUT_SECONDS == 30.0


def test_timeout_is_configurable() -> None:
    settings = _settings(llm_timeout_seconds=12.5)
    assert settings.llm_timeout_seconds == 12.5


@pytest.mark.parametrize("value", [0, -1, 60.1, 120])
def test_invalid_timeout_is_rejected(value: float) -> None:
    with pytest.raises(ValidationError):
        _settings(llm_timeout_seconds=value)


def test_openai_client_uses_timeout_and_disables_sdk_retries(
    tmp_path, monkeypatch
) -> None:
    captured: dict = {}
    fake_client = ScriptedClient([VALID_JSON])

    def fake_openai(**kwargs):
        captured.update(kwargs)
        return fake_client

    monkeypatch.setattr(llm, "OpenAI", fake_openai)
    service = LLMTriageService(
        _settings(llm_timeout_seconds=20),
        quarantine_path=tmp_path / "quarantine.jsonl",
        sleep=lambda _: None,
    )

    result = service.classify("I was charged twice.")

    assert result.category == "billing"
    assert captured["timeout"] == 20
    assert captured["max_retries"] == 0
    assert len(fake_client.calls) == 1


# --- Retry policy -----------------------------------------------------------


def test_retries_timeout_then_succeeds(tmp_path) -> None:
    service, client, sleeps, _ = _service(
        [_timeout_error(), VALID_JSON], tmp_path
    )
    result = service.classify("I was charged twice.")
    assert result.category == "billing"
    assert len(client.calls) == 2
    assert len(sleeps) == 1


def test_retries_429_then_succeeds(tmp_path) -> None:
    service, client, sleeps, _ = _service([_rate_limit_error(), VALID_JSON], tmp_path)
    result = service.classify("I was charged twice.")
    assert result.category == "billing"
    assert len(client.calls) == 2
    assert len(sleeps) == 1


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_retries_5xx_then_succeeds(tmp_path, status: int) -> None:
    service, client, sleeps, _ = _service(
        [_server_error(status), VALID_JSON], tmp_path
    )
    result = service.classify("I was charged twice.")
    assert result.category == "billing"
    assert len(client.calls) == 2
    assert len(sleeps) == 1


def test_retry_limit_is_bounded(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(llm.random, "random", lambda: 0.0)
    service, client, sleeps, path = _service(
        [_server_error(), _server_error(), _server_error()],
        tmp_path,
        llm_max_retries=2,
        llm_retry_base_delay_seconds=0.5,
    )
    result = service.classify("I was charged twice.")
    assert result == UNSURE_RESULT
    assert len(client.calls) == 3
    assert sleeps == [0.25, 0.5]
    assert not path.exists()


@pytest.mark.parametrize(
    "error_factory",
    [
        lambda: _status_error(BadRequestError, 400),
        lambda: _status_error(AuthenticationError, 401),
        lambda: _status_error(PermissionDeniedError, 403),
        lambda: _status_error(BadRequestError, 404),
        lambda: _status_error(BadRequestError, 422),
    ],
)
def test_permanent_client_errors_are_not_retried(tmp_path, error_factory) -> None:
    service, client, sleeps, _ = _service(
        [error_factory(), VALID_JSON], tmp_path
    )
    result = service.classify("I was charged twice.")
    assert result == UNSURE_RESULT
    assert len(client.calls) == 1
    assert sleeps == []


def test_retry_after_header_is_respected(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(llm.random, "random", lambda: 0.0)
    service, client, sleeps, _ = _service(
        [_rate_limit_error("2.5"), VALID_JSON], tmp_path
    )
    result = service.classify("I was charged twice.")
    assert result.category == "billing"
    assert len(client.calls) == 2
    assert sleeps == [2.5]


def test_retry_after_is_capped_by_max_delay(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(llm.random, "random", lambda: 0.0)
    service, client, sleeps, _ = _service(
        [_rate_limit_error("120"), VALID_JSON],
        tmp_path,
        llm_retry_max_delay_seconds=5.0,
    )
    result = service.classify("I was charged twice.")
    assert result.category == "billing"
    assert sleeps == [5.0]


def test_exponential_backoff_uses_equal_jitter() -> None:
    kwargs = {
        "retry_after": None,
        "base_delay": 0.5,
        "max_delay": 8.0,
    }
    no_jitter = [llm._compute_retry_delay(i, random_value=0.0, **kwargs) for i in range(3)]
    full_jitter = [llm._compute_retry_delay(i, random_value=1.0, **kwargs) for i in range(3)]
    assert no_jitter == [0.25, 0.5, 1.0]
    assert full_jitter == [0.5, 1.0, 2.0]
    assert llm._compute_retry_delay(10, random_value=0.0, **kwargs) == 4.0


def test_retry_after_overrides_backoff() -> None:
    delay = llm._compute_retry_delay(
        0,
        retry_after=1.5,
        base_delay=4.0,
        max_delay=8.0,
        random_value=0.0,
    )
    assert delay == 1.5


def test_retryable_classification() -> None:
    assert llm._is_retryable_error(_timeout_error()) is True
    assert llm._is_retryable_error(_rate_limit_error()) is True
    assert llm._is_retryable_error(_server_error(500)) is True
    assert llm._is_retryable_error(_server_error(503)) is True
    assert llm._is_retryable_error(_status_error(BadRequestError, 400)) is False
    assert llm._is_retryable_error(_status_error(AuthenticationError, 401)) is False
    assert llm._is_retryable_error(_status_error(PermissionDeniedError, 403)) is False


# --- Structured usage logging ----------------------------------------------


def test_structured_usage_log_for_success(tmp_path, caplog) -> None:
    usage = SimpleNamespace(prompt_tokens=120, completion_tokens=35)
    service, client, _, _ = _service([(VALID_JSON, usage)], tmp_path)

    with caplog.at_level(logging.INFO, logger="app.services.llm"):
        result = service.classify("I was charged twice.")

    assert result.category == "billing"
    records = _usage_records(caplog)
    assert len(records) == 1
    record = records[0]
    assert record["prompt_version"] == "triage-v1"
    assert record["model"] == "test-model"
    assert record["input_tokens"] == 120
    assert record["output_tokens"] == 35
    assert isinstance(record["duration_ms"], (int, float))
    assert record["duration_ms"] >= 0
    assert record["is_repair"] is False
    assert RAW_MARKER not in caplog.text
    assert "test-llm-key" not in caplog.text


def test_missing_usage_is_not_invented(tmp_path, caplog) -> None:
    service, _, _, _ = _service([VALID_JSON], tmp_path)
    with caplog.at_level(logging.INFO, logger="app.services.llm"):
        service.classify("I was charged twice.")
    record = _usage_records(caplog)[0]
    assert record["input_tokens"] is None
    assert record["output_tokens"] is None


def test_repair_call_is_logged_as_repair(tmp_path, caplog) -> None:
    usage = SimpleNamespace(prompt_tokens=80, completion_tokens=20)
    service, client, _, path = _service(
        [RAW_INVALID, (VALID_JSON, usage)], tmp_path
    )

    with caplog.at_level(logging.INFO, logger="app.services.llm"):
        result = service.classify("I was charged twice.")

    assert result.category == "billing"
    assert len(client.calls) == 2
    records = _usage_records(caplog)
    assert [r["is_repair"] for r in records] == [False, True]
    assert all(r["prompt_version"] == "triage-v1" for r in records)
    assert all(r["model"] == "test-model" for r in records)
    assert records[1]["input_tokens"] == 80
    assert records[1]["output_tokens"] == 20
    assert RAW_MARKER not in caplog.text
    assert not path.exists()


def test_failed_provider_call_logs_null_tokens(tmp_path, caplog) -> None:
    service, client, _, _ = _service(
        [_status_error(BadRequestError, 400)], tmp_path
    )
    with caplog.at_level(logging.INFO, logger="app.services.llm"):
        result = service.classify("I was charged twice.")
    assert result == UNSURE_RESULT
    records = _usage_records(caplog)
    assert len(records) == 1
    assert records[0]["input_tokens"] is None
    assert records[0]["output_tokens"] is None
    assert records[0]["outcome"] == "error"


# --- Kill switch ------------------------------------------------------------


def test_kill_switch_prevents_provider_call(tmp_path) -> None:
    service, client, sleeps, _ = _service(
        [VALID_JSON], tmp_path, llm_enabled=False, llm_stub=False
    )
    assert service.classify("I was charged twice.") == UNSURE_RESULT
    assert client.calls == []
    assert sleeps == []


def test_kill_switch_prevents_repair_call(tmp_path) -> None:
    service, client, sleeps, path = _service(
        [VALID_JSON], tmp_path, llm_enabled=False, llm_stub=False
    )
    with pytest.raises(TriageRepairFailedError):
        service._repair("I was charged twice.", RAW_INVALID, "Invalid output.")
    assert client.calls == []
    assert sleeps == []
    assert not path.exists()


def test_kill_switch_returns_safe_fallback_via_api(tmp_path) -> None:
    client_obj = ScriptedClient([VALID_JSON])
    service = LLMTriageService(
        _settings(llm_enabled=False, llm_stub=False),
        client=client_obj,
        quarantine_path=tmp_path / "quarantine.jsonl",
    )
    app.dependency_overrides[get_triage_service] = lambda: service
    try:
        with TestClient(app) as test_client:
            response = test_client.post(
                "/triage", json={"text": "I was charged twice."}
            )
    finally:
        app.dependency_overrides.pop(get_triage_service, None)

    assert response.status_code == 200
    assert response.json() == {
        "category": UNSURE_RESULT.category,
        "urgency": UNSURE_RESULT.urgency,
        "confidence": UNSURE_RESULT.confidence,
        "reason": UNSURE_RESULT.reason,
    }
    assert client_obj.calls == []


# --- Stage 3 repair and Stage 4 transport retries stay separate -------------


def test_repair_call_retries_transient_transport_error_then_succeeds(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(llm.random, "random", lambda: 0.0)
    service, client, sleeps, path = _service(
        [RAW_INVALID, _server_error(503), VALID_JSON],
        tmp_path,
        llm_retry_base_delay_seconds=0.5,
    )

    result = service.classify("I was charged twice.")

    assert result.category == "billing"
    assert len(client.calls) == 3
    assert sleeps == [0.25]
    assert not path.exists()


def test_repair_call_transport_failure_preserves_422_and_quarantine(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(llm.random, "random", lambda: 0.0)
    service, client, sleeps, path = _service(
        [RAW_INVALID, _server_error(), _server_error(), _server_error()],
        tmp_path,
        llm_max_retries=2,
        llm_retry_base_delay_seconds=0.5,
    )

    with pytest.raises(TriageRepairFailedError):
        service.classify("I was charged twice.")

    # 1 initial call plus 3 attempts for the repair call (1 + 2 retries).
    assert len(client.calls) == 4
    assert sleeps == [0.25, 0.5]
    assert path.is_file()
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["input"] == "I was charged twice."
    assert record["raw_output"] == RAW_INVALID
    assert record["prompt_version"] == "triage-v1"
    assert "test-llm-key" not in lines[0]


def test_invalid_output_does_not_use_transport_retries(tmp_path) -> None:
    service, client, sleeps, path = _service(
        [RAW_INVALID, RAW_INVALID], tmp_path, llm_max_retries=3
    )
    with pytest.raises(TriageRepairFailedError):
        service.classify("I was charged twice.")
    assert len(client.calls) == 2
    assert sleeps == []
    assert path.is_file()
