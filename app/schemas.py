"""Pydantic request and response models."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

MAX_TRIAGE_TEXT_LENGTH = 2000


class SignupRequest(BaseModel):
    """Credentials for creating a Supabase Auth user."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(description="User email address.")
    password: SecretStr = Field(
        min_length=8,
        max_length=128,
        description="Password with 8 to 128 characters.",
    )
    metadata: dict[str, str] | None = Field(
        default=None,
        description="Optional user metadata, stored by Supabase as user_metadata.",
    )

    @field_validator("password")
    @classmethod
    def password_must_not_be_blank(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("Password must not be blank.")
        return value

    @field_validator("metadata")
    @classmethod
    def validate_metadata(
        cls, value: dict[str, str] | None
    ) -> dict[str, str] | None:
        if value is None:
            return None
        if len(value) > 20:
            raise ValueError("metadata can contain at most 20 keys.")
        for key, item in value.items():
            if not key.strip() or len(key) > 50:
                raise ValueError(
                    "Each metadata key must contain 1 to 50 characters."
                )
            if len(item) > 500:
                raise ValueError(
                    "Each metadata value must contain at most 500 characters."
                )
        return value


class LoginRequest(BaseModel):
    """Credentials for password login."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(description="User email address.")
    password: SecretStr = Field(
        min_length=1,
        max_length=128,
        description="User password.",
    )


class TriageRequest(BaseModel):
    """Support message to classify.

    ``text`` is typed as any value here so the triage route can return
    HTTP 400 with one clear message for missing, non-string, empty, or blank
    input. The route checks the type and length itself.
    """

    model_config = ConfigDict(extra="forbid")

    text: Any = Field(
        default=None,
        description="Support message written by a user (non-empty string).",
    )


class TriageResponse(BaseModel):
    """Classification result for one support message."""

    category: Literal["billing", "bug", "feature", "other"]
    urgency: Literal["low", "normal", "high"]
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence from 0 to 1.",
    )
    reason: str = Field(
        min_length=1,
        max_length=300,
        description="One short sentence that explains the result.",
    )

    @field_validator("reason")
    @classmethod
    def reason_must_not_be_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Reason must not be empty or blank.")
        return stripped


class ErrorResponse(BaseModel):
    """Standard error body."""

    error: str


class ValidationErrorDetail(BaseModel):
    """One invalid request field."""

    field: str
    message: str
    type: str


class ValidationErrorResponse(ErrorResponse):
    """Validation error body with field details."""

    details: list[ValidationErrorDetail]


class PublicInfoResponse(BaseModel):
    """Public welcome message."""

    message: str


class UserOut(BaseModel):
    """Safe public representation of a Supabase Auth user."""

    id: str
    email: EmailStr | None = None
    email_confirmed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    last_sign_in_at: datetime | None = None
    user_metadata: dict[str, Any] = Field(default_factory=dict)


class DashboardResponse(BaseModel):
    """Welcome message for an authenticated user."""

    message: str
    status: Literal["authenticated"] = "authenticated"


class SessionTokens(BaseModel):
    """Token pair returned by Supabase Auth."""

    access_token: str = Field(repr=False)
    refresh_token: str = Field(repr=False)
    token_type: str = "bearer"
    expires_in: int
    expires_at: int | None = None


class SignupResponse(BaseModel):
    """Result of a signup request.

    ``session`` is null when Supabase requires email confirmation first.
    """

    message: str
    user: UserOut
    session: SessionTokens | None = None


class LoginResponse(BaseModel):
    """Result of a successful login."""

    access_token: str = Field(repr=False)
    refresh_token: str = Field(repr=False)
    token_type: str = "bearer"
    expires_in: int
    expires_at: int | None = None
    user: UserOut
