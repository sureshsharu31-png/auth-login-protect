"""Shared test configuration.

These dummy values let the app start without a real Supabase project. Tests
replace the auth service with a fake, so no network calls reach Supabase.
"""

import os

os.environ.setdefault("SUPABASE_URL", "https://test-project.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "test-anon-key")
os.environ.setdefault("LOGOUT_SCOPE", "global")
