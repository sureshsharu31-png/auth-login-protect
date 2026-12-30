"""Unit tests for the Supabase SDK adapter.

The SDK client is replaced with an in-memory fake. These tests prove how the
adapter calls the SDK and maps provider errors; they do not call Supabase.
"""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from supabase_auth.errors import (
    AuthApiError,
    AuthInvalidJwtError,
    AuthRetryableError,
    AuthSessionMissingError,
    AuthUnknownError,
    AuthWeakPasswordError,
)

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
from app.services.supabase_auth import SupabaseAuthService

SENTINEL = object()


def sdk_user(identities=SENTINEL, **overrides):
    values = {
        "id": "11111111-1111-1111-1111-111111111111",
        "email": "ada@example.com",
        "email_confirmed_at": datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc),
        "created_at": datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc),
        "updated_at": datetime(2026, 1, 3, 3, 4, 5, tzinfo=timezone.utc),
        "last_sign_in_at": datetime(2026, 1, 3, 3, 4, 5, tzinfo=timezone.utc),
        "user_metadata": {"display_name": "Ada"},
        "identities": [object()] if identities is SENTINEL else identities,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def sdk_session():
    return SimpleNamespace(
        access_token="access-token",
        refresh_token="refresh-token",
        token_type="bearer",
        expires_in=3600,
        expires_at=4102444800,
    )


class FakeAuthAPI:
    def __init__(self, owner: "FakeClient") -> None:
        self.owner = owner
        self.admin = SimpleNamespace(sign_out=self._sign_out)

    def sign_up(self, credentials):
        self.owner.signup_calls.append(credentials)
        if self.owner.signup_exc is not None:
            raise self.owner.signup_exc
        return SimpleNamespace(
            user=self.owner.signup_user,
            session=self.owner.signup_session,
        )

    def sign_in_with_password(self, credentials):
        self.owner.login_calls.append(credentials)
        if self.owner.login_exc is not None:
            raise self.owner.login_exc
        return SimpleNamespace(
            user=self.owner.login_user,
            session=self.owner.login_session,
        )

    def get_user(self, jwt):
        self.owner.verify_calls.append(jwt)
        if self.owner.verify_exc is not None:
            raise self.owner.verify_exc
        if self.owner.verify_response is not SENTINEL:
            return self.owner.verify_response
        return SimpleNamespace(user=self.owner.verify_user)

    def _sign_out(self, jwt, scope="global"):
        self.owner.logout_calls.append((jwt, scope))
        if self.owner.logout_exc is not None:
            raise self.owner.logout_exc


class FakeClient:
    def __init__(self) -> None:
        self.signup_calls = []
        self.login_calls = []
        self.verify_calls = []
        self.logout_calls = []
        self.signup_exc = None
        self.login_exc = None
        self.verify_exc = None
        self.logout_exc = None
        self.signup_user = sdk_user()
        self.signup_session = sdk_session()
        self.login_user = sdk_user()
        self.login_session = sdk_session()
        self.verify_user = sdk_user()
        self.verify_response = SENTINEL
        self.auth = FakeAuthAPI(self)


def make_service(client: FakeClient, scope: str = "global") -> SupabaseAuthService:
    settings = SimpleNamespace(
        supabase_url="https://example.supabase.co",
        supabase_key=SecretStr("anon-key"),
        logout_scope=scope,
    )
    return SupabaseAuthService(settings, client=client)


def test_signup_calls_sdk_and_maps_user_and_session() -> None:
    client = FakeClient()
    result = make_service(client).signup(
        email="ada@example.com", password="CorrectHorse1"
    )
    assert client.signup_calls == [
        {"email": "ada@example.com", "password": "CorrectHorse1"}
    ]
    assert result.user.id == "11111111-1111-1111-1111-111111111111"
    assert result.user.email == "ada@example.com"
    assert result.user.user_metadata == {"display_name": "Ada"}
    assert result.session is not None
    assert result.session.access_token == "access-token"
    assert result.session.refresh_token == "refresh-token"
    assert result.session.expires_in == 3600


def test_signup_sends_metadata_as_supabase_options() -> None:
    client = FakeClient()
    make_service(client).signup(
        email="ada@example.com",
        password="CorrectHorse1",
        metadata={"display_name": "Ada"},
    )
    assert client.signup_calls == [
        {
            "email": "ada@example.com",
            "password": "CorrectHorse1",
            "options": {"data": {"display_name": "Ada"}},
        }
    ]


def test_signup_returns_no_session_when_confirmation_is_required() -> None:
    client = FakeClient()
    client.signup_session = None
    result = make_service(client).signup(
        email="ada@example.com", password="CorrectHorse1"
    )
    assert result.session is None


@pytest.mark.parametrize(
    ("provider_error", "expected_error"),
    [
        (
            AuthApiError("User already registered", 422, "user_already_exists"),
            EmailAlreadyRegisteredError,
        ),
        (
            AuthApiError("Signups are disabled", 422, "signup_disabled"),
            SignupFailedError,
        ),
        (
            AuthApiError("Too many requests", 429, "over_request_rate_limit"),
            RateLimitError,
        ),
        (
            AuthApiError("Upstream failed", 500, "unexpected_failure"),
            AuthServiceUnavailableError,
        ),
        (
            AuthRetryableError("Network failure", 503),
            AuthServiceUnavailableError,
        ),
        (
            AuthUnknownError("Unexpected failure", RuntimeError("network")),
            AuthServiceUnavailableError,
        ),
    ],
)
def test_signup_maps_provider_errors(provider_error, expected_error) -> None:
    client = FakeClient()
    client.signup_exc = provider_error
    with pytest.raises(expected_error):
        make_service(client).signup(
            email="ada@example.com", password="CorrectHorse1"
        )


def test_signup_maps_weak_password_error() -> None:
    client = FakeClient()
    client.signup_exc = AuthWeakPasswordError(
        "Password is too weak", 422, ["length"]
    )
    with pytest.raises(WeakPasswordError):
        make_service(client).signup(
            email="ada@example.com", password="CorrectHorse1"
        )


def test_signup_treats_obfuscated_duplicate_user_as_conflict() -> None:
    client = FakeClient()
    client.signup_user = sdk_user(identities=[])
    with pytest.raises(EmailAlreadyRegisteredError):
        make_service(client).signup(
            email="ada@example.com", password="CorrectHorse1"
        )


def test_signup_without_user_returns_unavailable() -> None:
    client = FakeClient()
    client.signup_user = None
    with pytest.raises(AuthServiceUnavailableError):
        make_service(client).signup(
            email="ada@example.com", password="CorrectHorse1"
        )


def test_login_calls_sdk_and_maps_tokens() -> None:
    client = FakeClient()
    result = make_service(client).login(
        email="ada@example.com", password="CorrectHorse1"
    )
    assert client.login_calls == [
        {"email": "ada@example.com", "password": "CorrectHorse1"}
    ]
    assert result.user.email == "ada@example.com"
    assert result.session.access_token == "access-token"
    assert result.session.token_type == "bearer"


@pytest.mark.parametrize(
    ("provider_error", "expected_error"),
    [
        (
            AuthApiError(
                "Invalid login credentials", 400, "invalid_credentials"
            ),
            InvalidCredentialsError,
        ),
        (
            AuthApiError("Email not confirmed", 400, "email_not_confirmed"),
            EmailNotConfirmedError,
        ),
        (
            AuthApiError("Too many requests", 429, "over_request_rate_limit"),
            RateLimitError,
        ),
        (
            AuthApiError("Upstream failed", 503, "unexpected_failure"),
            AuthServiceUnavailableError,
        ),
        (
            AuthRetryableError("Network failure", 503),
            AuthServiceUnavailableError,
        ),
    ],
)
def test_login_maps_provider_errors(provider_error, expected_error) -> None:
    client = FakeClient()
    client.login_exc = provider_error
    with pytest.raises(expected_error):
        make_service(client).login(
            email="ada@example.com", password="CorrectHorse1"
        )


def test_login_without_session_returns_unavailable() -> None:
    client = FakeClient()
    client.login_session = None
    with pytest.raises(AuthServiceUnavailableError):
        make_service(client).login(
            email="ada@example.com", password="CorrectHorse1"
        )


def test_verify_token_calls_supabase_get_user() -> None:
    client = FakeClient()
    user = make_service(client).verify_token("header.payload.signature")
    assert client.verify_calls == ["header.payload.signature"]
    assert user.email == "ada@example.com"
    assert user.user_metadata == {"display_name": "Ada"}


@pytest.mark.parametrize(
    "token",
    [
        "",
        "not-a-jwt",
        "only.two",
        "a.b.c.d",
        "a..c",
        ".b.c",
        "a.b.",
        "a" * 9000 + ".b.c",
    ],
)
def test_verify_token_rejects_malformed_tokens_without_calling_supabase(
    token: str,
) -> None:
    client = FakeClient()
    with pytest.raises(InvalidTokenError):
        make_service(client).verify_token(token)
    assert client.verify_calls == []


@pytest.mark.parametrize(
    "provider_error",
    [AuthInvalidJwtError("Invalid JWT"), AuthSessionMissingError()],
)
def test_verify_token_maps_local_sdk_token_errors(provider_error) -> None:
    client = FakeClient()
    client.verify_exc = provider_error
    with pytest.raises(InvalidTokenError):
        make_service(client).verify_token("header.payload.signature")


@pytest.mark.parametrize(
    "provider_error",
    [
        AuthApiError("invalid JWT: token is expired", 403, "bad_jwt"),
        AuthApiError("invalid JWT: unable to parse", 400, "bad_jwt"),
        AuthApiError("User not found", 404, "user_not_found"),
        AuthApiError("Session not found", 403, "session_not_found"),
    ],
)
def test_verify_token_maps_expired_invalid_and_revoked_tokens_to_401(
    provider_error,
) -> None:
    client = FakeClient()
    client.verify_exc = provider_error
    with pytest.raises(InvalidTokenError):
        make_service(client).verify_token("header.payload.signature")


@pytest.mark.parametrize(
    "provider_error",
    [
        AuthRetryableError("Network failure", 503),
        AuthUnknownError("Unexpected failure", RuntimeError("network")),
        AuthApiError("Upstream failed", 503, "unexpected_failure"),
    ],
)
def test_verify_token_maps_provider_outage_to_503(provider_error) -> None:
    client = FakeClient()
    client.verify_exc = provider_error
    with pytest.raises(AuthServiceUnavailableError):
        make_service(client).verify_token("header.payload.signature")


def test_verify_token_maps_rate_limit() -> None:
    client = FakeClient()
    client.verify_exc = AuthApiError("Too many requests", 429, "rate_limit")
    with pytest.raises(RateLimitError):
        make_service(client).verify_token("header.payload.signature")


@pytest.mark.parametrize("response", [None, SimpleNamespace(user=None)])
def test_verify_token_without_user_is_invalid(response) -> None:
    client = FakeClient()
    client.verify_response = response
    with pytest.raises(InvalidTokenError):
        make_service(client).verify_token("header.payload.signature")


def test_logout_calls_sdk_admin_sign_out_with_global_scope() -> None:
    client = FakeClient()
    make_service(client).logout("header.payload.signature")
    assert client.logout_calls == [("header.payload.signature", "global")]


def test_logout_uses_configured_scope() -> None:
    client = FakeClient()
    make_service(client, scope="local").logout("header.payload.signature")
    assert client.logout_calls == [("header.payload.signature", "local")]


@pytest.mark.parametrize(
    ("provider_error", "expected_error"),
    [
        (
            AuthApiError("Session not found", 403, "session_not_found"),
            InvalidTokenError,
        ),
        (
            AuthApiError("Invalid JWT", 401, "bad_jwt"),
            InvalidTokenError,
        ),
        (
            AuthApiError("Too many requests", 429, "rate_limit"),
            RateLimitError,
        ),
        (
            AuthApiError("Upstream failed", 503, "unexpected_failure"),
            AuthServiceUnavailableError,
        ),
        (
            AuthRetryableError("Network failure", 503),
            AuthServiceUnavailableError,
        ),
        (
            AuthUnknownError("Unexpected failure", RuntimeError("network")),
            AuthServiceUnavailableError,
        ),
    ],
)
def test_logout_maps_provider_errors(provider_error, expected_error) -> None:
    client = FakeClient()
    client.logout_exc = provider_error
    with pytest.raises(expected_error):
        make_service(client).logout("header.payload.signature")
