"""LLM integration for support-message triage.

Stage 1 adds the request/response flow and stub mode. The real prompt and
provider call are added in later stages. No network call is made here.
"""

from dataclasses import dataclass
from typing import Literal

from app.config import Settings

TriageCategory = Literal["billing", "bug", "feature", "other"]
TriageUrgency = Literal["low", "normal", "high"]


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


class LLMTriageService:
    """Service for support-message classification.

    The constructor only stores settings. Keep API keys inside the settings
    object and never log or return them.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def classify(self, text: str) -> TriageResult:
        """Classify one message.

        - Stub mode (LLM_STUB=true): return the hard-coded stub result.
        - Otherwise: return the safe "unsure" result until the real LLM call
          is added in a later stage.
        """

        _ = text
        if self._settings.llm_stub:
            return STUB_RESULT
        return UNSURE_RESULT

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
