"""Support-message triage route."""

from fastapi import APIRouter, Depends

from app.dependencies import get_triage_service
from app.exceptions import (
    TriageTextEmptyError,
    TriageTextInvalidError,
    TriageTextTooLongError,
)
from app.schemas import (
    MAX_TRIAGE_TEXT_LENGTH,
    ErrorResponse,
    TriageRequest,
    TriageResponse,
    ValidationErrorResponse,
)
from app.services.llm import LLMTriageService

router = APIRouter(tags=["Triage"])


@router.post(
    "/triage",
    response_model=TriageResponse,
    summary="Classify a support message",
    description=(
        "Classify a support message into a category, urgency, confidence, "
        "and a short reason. When `LLM_STUB=true`, the endpoint returns a "
        "hard-coded stub result and makes no LLM call. When `LLM_ENABLED=false`, "
        "the kill switch returns the safe unsure result and makes no provider "
        "call. Provider requests use a 30 second timeout by default and retry "
        "only timeout, HTTP 429, and HTTP 5xx failures. When the LLM output is "
        "not valid, the service makes one repair request. If the repair also "
        "fails, the endpoint returns 422 with a safe error and logs the failure "
        "to `logs/quarantine.jsonl`. No token is needed."
    ),
    responses={
        400: {
            "model": ErrorResponse,
            "description": (
                "Field 'text' is missing, not a string, empty, blank, or too long."
            ),
        },
        422: {
            "model": ValidationErrorResponse,
            "description": (
                "Request body has unknown fields or invalid JSON. Also returned "
                "when the LLM result is still invalid after one repair attempt."
            ),
        },
    },
)
def triage(
    payload: TriageRequest | None = None,
    service: LLMTriageService = Depends(get_triage_service),
) -> TriageResponse:
    raw_text = payload.text if payload is not None else None
    if not isinstance(raw_text, str):
        raise TriageTextInvalidError()

    text = raw_text.strip()
    if not text:
        raise TriageTextEmptyError()
    if len(text) > MAX_TRIAGE_TEXT_LENGTH:
        raise TriageTextTooLongError()

    result = service.classify(text)
    return TriageResponse(
        category=result.category,
        urgency=result.urgency,
        confidence=result.confidence,
        reason=result.reason,
    )
