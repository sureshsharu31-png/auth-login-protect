"""Supabase Auth adapter.

All calls to Supabase live here. Routes and dependencies never touch the SDK
directly, which keeps the HTTP layer small and easy to test.
"""

from supabase import Client, create_client

from app.config import Settings


class SupabaseAuthService:
    """Thin wrapper around the Supabase Auth Python SDK."""

    def __init__(self, settings: Settings, client: Client | None = None) -> None:
        self._settings = settings
        self._client = client or create_client(
            str(settings.supabase_url),
            settings.supabase_key.get_secret_value(),
        )
