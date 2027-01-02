"""Application exceptions.

Each exception maps to one HTTP status and a safe, client-facing message.
Provider error details stay inside the service layer and are never returned.
"""

from typing import ClassVar


class APIError(Exception):
    """Base class for expected API errors."""

    status_code: ClassVar[int] = 500
    default_message: ClassVar[str] = "Internal server error"
    default_headers: ClassVar[dict[str, str] | None] = None

    def __init__(
        self,
        message: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.message = message or self.default_message
        merged_headers = dict(self.default_headers or {})
        if headers:
            merged_headers.update(headers)
        self.headers = merged_headers or None
        super().__init__(self.message)


class AccessTokenRequiredError(APIError):
    status_code = 401
    default_message = "Access token required"
    default_headers = {"WWW-Authenticate": "Bearer"}


class InvalidTokenError(APIError):
    status_code = 401
    default_message = "Invalid or expired token"
    default_headers = {"WWW-Authenticate": "Bearer"}


class SignupFailedError(APIError):
    status_code = 400
    default_message = "Signup failed. Check the input and try again."


class EmailAlreadyRegisteredError(APIError):
    status_code = 409
    default_message = "An account with this email already exists."


class WeakPasswordError(APIError):
    status_code = 422
    default_message = "Password does not meet the Supabase password requirements."


class InvalidCredentialsError(APIError):
    status_code = 401
    default_message = "Invalid login credentials"


class EmailNotConfirmedError(APIError):
    status_code = 403
    default_message = (
        "Email not confirmed. Confirm your email address before logging in."
    )


class RateLimitError(APIError):
    status_code = 429
    default_message = "Too many requests. Try again later."
    default_headers = {"Retry-After": "60"}


class AuthServiceUnavailableError(APIError):
    status_code = 503
    default_message = "Authentication service is temporarily unavailable."


class TriageTextInvalidError(APIError):
    status_code = 400
    default_message = (
        "Field 'text' is required and must be a non-empty string."
    )


class TriageTextEmptyError(APIError):
    status_code = 400
    default_message = "Field 'text' must not be empty or blank."


class TriageTextTooLongError(APIError):
    status_code = 400
    default_message = (
        "Field 'text' is too long. Maximum length is 2000 characters."
    )


class TriageRepairFailedError(APIError):
    status_code = 422
    default_message = (
        "The LLM did not return a valid triage result after one repair attempt. "
        "Try again later."
    )
