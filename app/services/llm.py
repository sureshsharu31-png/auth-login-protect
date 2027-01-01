"""LLM integration skeleton for support-message triage.

Stage 0 only defines the structure. The real prompt, provider call, and the
``POST /triage`` route are added in later stages. No network call is made here.
"""

from dataclasses import dataclass

from app.config import Settings

TriageCategory = str  # "billing" | "bug" | "feature" | "other"
TriageUrgency = str  # "low" | "normal" | "high"


@dataclass(frozen=True)
class TriageResult:
    """Result of classifying one support message."""

    category: TriageCategory
    urgency: TriageUrgency
    confidence: float
    reason: str


# Safe fallback used when the classifier is unsure, disabled, or in stub mode.
UNSURE_RESULT = TriageResult(
    category="other",
    urgency="normal",
    confidence=0.2,
    reason="The message does not clearly match a known category.",
)


class LLMTriageService:
    """Placeholder service for support-message classification.

    The constructor only stores settings. Later stages add the LLM client and
    the classification call. Keep API keys inside the settings object and never
    log or return them.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def classify(self, text: str) -> TriageResult:
        """Return a safe "unsure" result until the LLM call is implemented."""

        _ = text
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
