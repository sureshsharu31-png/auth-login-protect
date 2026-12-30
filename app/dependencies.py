"""Reusable FastAPI dependencies."""

from functools import lru_cache

from fastapi import Depends

from app.config import Settings, get_settings
from app.services.supabase_auth import SupabaseAuthService


@lru_cache(maxsize=8)
def _build_auth_service(settings: Settings) -> SupabaseAuthService:
    """Create one auth service per settings object."""

    return SupabaseAuthService(settings)


def get_auth_service(
    settings: Settings = Depends(get_settings),
) -> SupabaseAuthService:
    """Return the shared Supabase Auth service."""

    return _build_auth_service(settings)
