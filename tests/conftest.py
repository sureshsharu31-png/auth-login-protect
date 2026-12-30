"""Shared test configuration and a fake Supabase Auth service.

These dummy values let the app start without a real Supabase project. Tests
replace the auth service with a fake, so no network calls reach Supabase.
The opt-in tests in test_live_supabase.py use the real service instead.
"""

import os
from datetime import datetime, timezone

# Live tests must see real credentials from the shell or from .env.
if os.getenv("RUN_LIVE_SUPABASE_TESTS") != "1":
    os.environ.setdefault("SUPABASE_URL", "https://test-project.supabase.co")
    os.environ.setdefault("SUPABASE_KEY", "test-anon-key")
    os.environ.setdefault("LOGOUT_SCOPE", "global")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.dependencies import _build_auth_service, get_auth_service  # noqa: E402
from app.exceptions import (  # noqa: E402
    AuthServiceUnavailableError,
    InvalidCredentialsError,
    InvalidTokenError,
)
from app.main import app  # noqa: E402
from app.schemas import SessionTokens, UserOut  # noqa: E402
from app.services.supabase_auth import LoginResult, SignupResult  # noqa: E402

PASSWORD = "CorrectHorse1"
USER_ID = "11111111-1111-1111-1111-111111111111"
USER_EMAIL = "ada@example.com"
VALID_TOKEN = "valid-token"
EXPIRED_TOKEN = "expired-token"
INVALID_TOKEN = "invalid-token"
UNAVAILABLE_TOKEN = "unavailable-token"


class FakeAuthService:
    """In-memory stand-in for SupabaseAuthService used by API tests."""

    def __init__(self) -> None:
        self.user = UserOut(
            id=USER_ID,
            email=USER_EMAIL,
            email_confirmed_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc),
            created_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc),
            last_sign_in_at=datetime(2026, 1, 3, 3, 4, 5, tzinfo=timezone.utc),
            user_metadata={"display_name": "Ada"},
        )
        self.session_on_signup = True
        self.signup_calls: list[dict] = []
        self.login_calls: list[dict] = []
        self.verify_calls: list[str] = []
        self.logout_calls: list[str] = []
        self.signup_error: Exception | None = None
        self.login_error: Exception | None = None
        self.logout_error: Exception | None = None
        self.revoked_tokens: set[str] = set()
        self.verify_errors: dict[str, Exception] = {
            EXPIRED_TOKEN: InvalidTokenError(),
            INVALID_TOKEN: InvalidTokenError(),
            UNAVAILABLE_TOKEN: AuthServiceUnavailableError(),
        }

    def _session(self) -> SessionTokens:
        return SessionTokens(
            access_token=VALID_TOKEN,
            refresh_token="refresh-token",
            token_type="bearer",
            expires_in=3600,
            expires_at=4102444800,
        )

    def signup(
        self,
        *,
        email: str,
        password: str,
        metadata: dict[str, str] | None = None,
    ) -> SignupResult:
        self.signup_calls.append(
            {"email": email, "password": password, "metadata": metadata}
        )
        if self.signup_error is not None:
            raise self.signup_error
        user = self.user.model_copy(
            update={"email": email, "user_metadata": metadata or {}}
        )
        return SignupResult(
            user=user,
            session=self._session() if self.session_on_signup else None,
        )

    def login(self, *, email: str, password: str) -> LoginResult:
        self.login_calls.append({"email": email, "password": password})
        if self.login_error is not None:
            raise self.login_error
        if email != USER_EMAIL or password != PASSWORD:
            raise InvalidCredentialsError()
        return LoginResult(user=self.user, session=self._session())

    def verify_token(self, access_token: str) -> UserOut:
        self.verify_calls.append(access_token)
        if access_token in self.revoked_tokens:
            raise InvalidTokenError()
        if access_token in self.verify_errors:
            raise self.verify_errors[access_token]
        if access_token != VALID_TOKEN:
            raise InvalidTokenError()
        return self.user

    def logout(self, access_token: str) -> None:
        self.logout_calls.append(access_token)
        if self.logout_error is not None:
            raise self.logout_error
        if access_token != VALID_TOKEN or access_token in self.revoked_tokens:
            raise InvalidTokenError()
        self.revoked_tokens.add(access_token)


@pytest.fixture(scope="session", autouse=True)
def _clean_caches() -> None:
    get_settings.cache_clear()
    _build_auth_service.cache_clear()
    yield
    app.dependency_overrides.clear()
    get_settings.cache_clear()
    _build_auth_service.cache_clear()


@pytest.fixture
def fake_auth() -> FakeAuthService:
    return FakeAuthService()


@pytest.fixture
def client(fake_auth: FakeAuthService):
    app.dependency_overrides[get_auth_service] = lambda: fake_auth
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {VALID_TOKEN}"}
