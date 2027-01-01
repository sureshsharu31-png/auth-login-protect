"""LLM integration for support-message triage.

Stage 2 loads the versioned system prompt from ``prompts/triage-v1.md`` and
sends the customer text as a separate user message. Stub mode still returns a
hard-coded result with no LLM call. Repair logic is added in a later stage.
"""

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from openai import OpenAI, OpenAIError
from pydantic import ValidationError

from app.config import Settings
from app.schemas import TriageResponse

logger = logging.getLogger(__name__)

TriageCategory = Literal["billing", "bug", "feature", "other"]
TriageUrgency = Literal["low", "normal", "high"]

PROMPT_VERSION = "triage-v1"
PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / f"{PROMPT_VERSION}.md"
LLM_TEMPERATURE = 0.0
REQUEST_TIMEOUT_SECONDS = 30.0


@dataclass(frozen=True)
class TriageResult:
    """Result of classifying one support message."""

    category: TriageCategory
    urgency: TriageUrgency
    confidence: float
    reason: str


# Safe fallback used when the classifier is unsure or not enabled yet.
UNSURE_RESULT = TriageResult(
    category="other",
    urgency="normal",
    confidence=0.2,
    reason="The message does not clearly match a known category.",
)

# Hard-coded result returned in stub mode (LLM_STUB=true). No LLM call is made.
STUB_RESULT = TriageResult(
    category="other",
    urgency="normal",
    confidence=0.2,
    reason="Stub mode is on, so the message was not sent to an LLM.",
)


def load_system_prompt() -> str:
    """Read the versioned system prompt from disk."""

    return PROMPT_PATH.read_text(encoding="utf-8").strip()


def build_messages(text: str) -> list[dict[str, str]]:
    """Put the prompt in the system message and the customer text in the user message."""

    return [
        {"role": "system", "content": load_system_prompt()},
        {"role": "user", "content": text},
    ]


class LLMTriageService:
    """Service for support-message classification.

    The constructor only stores settings and an optional client. Keep API keys
    inside the settings object and never log or return them.
    """

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self._settings = settings
        self._client = client

    def classify(self, text: str) -> TriageResult:
        """Classify one message.

        - Stub mode (LLM_STUB=true): return the hard-coded stub result.
        - LLM not enabled: return the safe "unsure" result.
        - Otherwise: call the provider with the versioned system prompt and the
          customer text as a separate user message.
        """

        if self._settings.llm_stub:
            return STUB_RESULT
        if not self._settings.llm_enabled:
            return UNSURE_RESULT

        self._ensure_configured()
        try:
            content = self._call_provider(text)
            return _parse_result(content)
        except (OpenAIError, ValueError, ValidationError):
            logger.warning("LLM triage failed. Returning the unsure result.")
            return UNSURE_RESULT

    def _call_provider(self, text: str) -> str:
        """Send the system prompt and the customer text to the provider."""

        client = self._client or OpenAI(
            base_url=self._settings.llm_base_url.strip(),
            api_key=self._settings.llm_api_key.get_secret_value().strip(),
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response = client.chat.completions.create(
            model=self._settings.llm_model.strip(),
            messages=build_messages(text),
            temperature=LLM_TEMPERATURE,
        )
        if not response.choices:
            raise ValueError("LLM returned no choices.")
        content = response.choices[0].message.content
        if not content:
            raise ValueError("LLM returned an empty response.")
        return content

    def _ensure_configured(self) -> None:
        """Check required LLM settings before a real provider call."""

        settings = self._settings
        if not settings.llm_enabled or settings.llm_stub:
            return
        for name, value in (
            ("LLM_BASE_URL", settings.llm_base_url.strip()),
            ("LLM_MODEL", settings.llm_model.strip()),
            ("LLM_API_KEY", settings.llm_api_key.get_secret_value().strip()),
        ):
            if not value:
                raise RuntimeError(f"{name} is required when LLM_ENABLED=true.")


def _parse_result(content: str) -> TriageResult:
    """Validate the provider response against the TriageResponse schema."""

    data = json.loads(content)
    validated = TriageResponse.model_validate(data)
    return TriageResult(
        category=validated.category,
        urgency=validated.urgency,
        confidence=validated.confidence,
        reason=validated.reason,
    )
