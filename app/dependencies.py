"""Reusable FastAPI dependencies."""

from dataclasses import dataclass, field
from functools import lru_cache

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings
from app.exceptions import AccessTokenRequiredError
from app.schemas import UserOut
from app.services.llm import LLMTriageService
from app.services.supabase_auth import SupabaseAuthService

bearer_scheme = HTTPBearer(
    scheme_name="BearerAuth",
    bearerFormat="JWT",
    description=(
        "Supabase access token from POST /auth/login. Paste only the token; "
        "Swagger adds the 'Bearer ' prefix."
    ),
    auto_error=False,
)


@dataclass(frozen=True)
class AuthenticatedSession:
    """Verified user plus the access token that proved their identity."""

    user: UserOut
    access_token: str = field(repr=False)


@lru_cache(maxsize=8)
def _build_auth_service(settings: Settings) -> SupabaseAuthService:
    """Create one auth service per settings object."""

    return SupabaseAuthService(settings)


def get_auth_service(
    settings: Settings = Depends(get_settings),
) -> SupabaseAuthService:
    """Return the shared Supabase Auth service."""

    return _build_auth_service(settings)


def get_current_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    auth: SupabaseAuthService = Depends(get_auth_service),
) -> AuthenticatedSession:
    """Extract and verify the Bearer token with Supabase Auth."""

    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise AccessTokenRequiredError

    access_token = credentials.credentials.strip()
    user = auth.verify_token(access_token)
    return AuthenticatedSession(user=user, access_token=access_token)


def get_current_user(
    session: AuthenticatedSession = Depends(get_current_session),
) -> UserOut:
    """Return only the verified user for routes that do not need the token."""

    return session.user


def get_triage_service(
    settings: Settings = Depends(get_settings),
) -> LLMTriageService:
    """Return a triage service built from the current settings."""

    return LLMTriageService(settings)
