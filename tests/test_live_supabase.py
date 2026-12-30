"""Opt-in end-to-end test against a real Supabase project.

This test is skipped by default. To run it:

    RUN_LIVE_SUPABASE_TESTS=1 pytest -m live

Set SUPABASE_URL and SUPABASE_KEY in the shell or in .env first. The test
creates a real user with a random @example.com address. If email confirmation
is enabled in Supabase, the test skips after signup. No test result is claimed
without real credentials.
"""

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.getenv("RUN_LIVE_SUPABASE_TESTS") != "1",
        reason="Set RUN_LIVE_SUPABASE_TESTS=1 and real Supabase credentials to run.",
    ),
]


def test_real_supabase_auth_flow() -> None:
    from app.config import get_settings
    from app.dependencies import _build_auth_service
    from app.main import app

    get_settings.cache_clear()
    _build_auth_service.cache_clear()
    try:
        get_settings()
    except ValidationError:
        pytest.skip("SUPABASE_URL and SUPABASE_KEY are not configured.")

    email = f"auth-login-protect-{uuid.uuid4().hex[:12]}@example.com"
    password = f"LiveTest-{uuid.uuid4().hex[:16]}-1"

    with TestClient(app) as client:
        signup = client.post(
            "/auth/signup",
            json={
                "email": email,
                "password": password,
                "metadata": {"source": "live-supabase-test"},
            },
        )
        assert signup.status_code == 201, signup.text
        signup_body = signup.json()
        assert signup_body["user"]["email"] == email

        if signup_body["session"] is None:
            pytest.skip(
                "Supabase requires email confirmation. Confirm the test user "
                "or disable email confirmation to run the full flow."
            )

        login = client.post(
            "/auth/login", json={"email": email, "password": password}
        )
        assert login.status_code == 200, login.text
        access_token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {access_token}"}

        profile = client.get("/protected/profile", headers=headers)
        assert profile.status_code == 200, profile.text
        assert profile.json()["email"] == email

        dashboard = client.get("/protected/dashboard", headers=headers)
        assert dashboard.status_code == 200, dashboard.text
        assert dashboard.json()["status"] == "authenticated"

        invalid = client.get(
            "/protected/profile",
            headers={"Authorization": "Bearer invalid.token.value"},
        )
        assert invalid.status_code == 401

        logout = client.post("/auth/logout", headers=headers)
        assert logout.status_code == 204, logout.text

        after_logout = client.get("/protected/profile", headers=headers)
        assert after_logout.status_code == 401, after_logout.text
