"""Supabase Auth adapter.

All calls to Supabase live here. Routes and dependencies never touch the SDK
directly, which keeps the HTTP layer small and easy to test.
"""

from dataclasses import dataclass
from typing import Any

from supabase import Client, create_client
from supabase_auth.errors import (
    AuthApiError,
    AuthInvalidJwtError,
    AuthRetryableError,
    AuthSessionMissingError,
    AuthUnknownError,
    AuthWeakPasswordError,
)

from app.config import Settings
from app.exceptions import (
    AuthServiceUnavailableError,
    EmailAlreadyRegisteredError,
    EmailNotConfirmedError,
    InvalidCredentialsError,
    InvalidTokenError,
    RateLimitError,
    SignupFailedError,
    WeakPasswordError,
)
from app.schemas import SessionTokens, UserOut


@dataclass(frozen=True)
class SignupResult:
    """Domain result for signup."""

    user: UserOut
    session: SessionTokens | None


@dataclass(frozen=True)
class LoginResult:
    """Domain result for login."""

    user: UserOut
    session: SessionTokens


def _status(exc: AuthApiError) -> int | None:
    return getattr(exc, "status", None)


def _code(exc: AuthApiError) -> str:
    return getattr(exc, "code", None) or ""


def _is_duplicate(exc: AuthApiError) -> bool:
    message = str(getattr(exc, "message", exc)).lower()
    return _code(exc) in {"user_already_exists", "email_exists"} or (
        "already registered" in message or "already exists" in message
    )


def _to_user(user: Any) -> UserOut:
    try:
        return UserOut(
            id=str(user.id),
            email=getattr(user, "email", None),
            email_confirmed_at=getattr(user, "email_confirmed_at", None),
            created_at=getattr(user, "created_at", None),
            updated_at=getattr(user, "updated_at", None),
            last_sign_in_at=getattr(user, "last_sign_in_at", None),
            user_metadata=dict(getattr(user, "user_metadata", None) or {}),
        )
    except Exception as exc:
        raise AuthServiceUnavailableError(
            "Authentication service returned an invalid user."
        ) from exc


def _to_session(session: Any) -> SessionTokens:
    try:
        return SessionTokens(
            access_token=session.access_token,
            refresh_token=session.refresh_token,
            token_type=getattr(session, "token_type", None) or "bearer",
            expires_in=int(getattr(session, "expires_in", 0) or 0),
            expires_at=getattr(session, "expires_at", None),
        )
    except Exception as exc:
        raise AuthServiceUnavailableError(
            "Authentication service returned an invalid session."
        ) from exc


class SupabaseAuthService:
    """Thin wrapper around the Supabase Auth Python SDK."""

    def __init__(self, settings: Settings, client: Client | None = None) -> None:
        self._settings = settings
        self._client = client or create_client(
            str(settings.supabase_url),
            settings.supabase_key.get_secret_value(),
        )

    def signup(
        self,
        *,
        email: str,
        password: str,
        metadata: dict[str, str] | None = None,
    ) -> SignupResult:
        """Create a Supabase user with email and password."""

        credentials: dict[str, Any] = {"email": email, "password": password}
        if metadata:
            credentials["options"] = {"data": metadata}

        try:
            response = self._client.auth.sign_up(credentials)
        except AuthWeakPasswordError as exc:
            raise WeakPasswordError from exc
        except AuthApiError as exc:
            if _is_duplicate(exc):
                raise EmailAlreadyRegisteredError from exc
            if _status(exc) == 429:
                raise RateLimitError from exc
            if (_status(exc) or 0) >= 500:
                raise AuthServiceUnavailableError from exc
            raise SignupFailedError from exc
        except (AuthRetryableError, AuthUnknownError) as exc:
            raise AuthServiceUnavailableError from exc
        except Exception as exc:
            raise AuthServiceUnavailableError from exc

        user = getattr(response, "user", None)
        if user is None:
            raise AuthServiceUnavailableError(
                "Authentication service returned no user."
            )

        # With email confirmation enabled, Supabase hides duplicate emails by
        # returning an obfuscated user with an empty identities list.
        if getattr(user, "identities", None) == []:
            raise EmailAlreadyRegisteredError

        raw_session = getattr(response, "session", None)
        return SignupResult(
            user=_to_user(user),
            session=_to_session(raw_session) if raw_session is not None else None,
        )

    def login(self, *, email: str, password: str) -> LoginResult:
        """Authenticate with email and password and return the token pair."""

        try:
            response = self._client.auth.sign_in_with_password(
                {"email": email, "password": password}
            )
        except AuthApiError as exc:
            message = str(getattr(exc, "message", exc)).lower()
            if _code(exc) == "email_not_confirmed" or "email not confirmed" in message:
                raise EmailNotConfirmedError from exc
            if _status(exc) == 429:
                raise RateLimitError from exc
            if (_status(exc) or 0) >= 500:
                raise AuthServiceUnavailableError from exc
            raise InvalidCredentialsError from exc
        except (AuthRetryableError, AuthUnknownError) as exc:
            raise AuthServiceUnavailableError from exc
        except Exception as exc:
            raise AuthServiceUnavailableError from exc

        user = getattr(response, "user", None)
        raw_session = getattr(response, "session", None)
        if user is None or raw_session is None:
            raise AuthServiceUnavailableError(
                "Authentication service returned no session."
            )
        return LoginResult(user=_to_user(user), session=_to_session(raw_session))

    def verify_token(self, access_token: str) -> UserOut:
        """Verify a Supabase access token and return its user.

        Supabase Auth checks the token server-side. This method never decodes
        or trusts JWT claims locally.
        """

        parts = access_token.split(".")
        if len(parts) != 3 or not all(parts) or len(access_token) > 8192:
            raise InvalidTokenError

        try:
            response = self._client.auth.get_user(access_token)
        except (AuthInvalidJwtError, AuthSessionMissingError) as exc:
            raise InvalidTokenError from exc
        except AuthApiError as exc:
            if _status(exc) == 429:
                raise RateLimitError from exc
            if (_status(exc) or 0) >= 500:
                raise AuthServiceUnavailableError from exc
            # Supabase returns 400/401/403/404 for malformed, expired, revoked,
            # or unknown-user tokens. All of these are authentication failures.
            raise InvalidTokenError from exc
        except (AuthRetryableError, AuthUnknownError) as exc:
            raise AuthServiceUnavailableError from exc
        except Exception as exc:
            raise AuthServiceUnavailableError from exc

        user = getattr(response, "user", None)
        if user is None:
            raise InvalidTokenError
        return _to_user(user)

    def logout(self, access_token: str) -> None:
        """Revoke the Supabase session that issued this access token.

        The SDK's admin.sign_out(jwt) call sends the user's own JWT as the
        Authorization header, so the anon/publishable key is sufficient. No
        service-role key is used.
        """

        try:
            self._client.auth.admin.sign_out(
                access_token,
                scope=self._settings.logout_scope,
            )
        except (AuthInvalidJwtError, AuthSessionMissingError) as exc:
            raise InvalidTokenError from exc
        except AuthApiError as exc:
            if _status(exc) == 429:
                raise RateLimitError from exc
            if (_status(exc) or 0) >= 500:
                raise AuthServiceUnavailableError from exc
            raise InvalidTokenError from exc
        except (AuthRetryableError, AuthUnknownError) as exc:
            raise AuthServiceUnavailableError from exc
        except Exception as exc:
            raise AuthServiceUnavailableError from exc
