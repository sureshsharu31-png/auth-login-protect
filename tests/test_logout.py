"""Logout route tests."""

from fastapi.testclient import TestClient

from app.exceptions import AuthServiceUnavailableError
from tests.conftest import EXPIRED_TOKEN, INVALID_TOKEN, VALID_TOKEN


def test_logout_returns_204_and_revokes_token(
    client: TestClient, fake_auth, auth_headers: dict[str, str]
) -> None:
    response = client.post("/auth/logout", headers=auth_headers)
    assert response.status_code == 204
    assert response.content == b""
    assert fake_auth.verify_calls == [VALID_TOKEN]
    assert fake_auth.logout_calls == [VALID_TOKEN]
    assert fake_auth.revoked_tokens == {VALID_TOKEN}


def test_revoked_token_cannot_reach_protected_routes(
    client: TestClient, fake_auth, auth_headers: dict[str, str]
) -> None:
    assert client.post("/auth/logout", headers=auth_headers).status_code == 204

    profile = client.get("/protected/profile", headers=auth_headers)
    dashboard = client.get("/protected/dashboard", headers=auth_headers)
    assert profile.status_code == 401
    assert profile.json() == {"error": "Invalid or expired token"}
    assert dashboard.status_code == 401
    assert dashboard.json() == {"error": "Invalid or expired token"}


def test_second_logout_with_same_token_returns_401(
    client: TestClient, fake_auth, auth_headers: dict[str, str]
) -> None:
    assert client.post("/auth/logout", headers=auth_headers).status_code == 204
    response = client.post("/auth/logout", headers=auth_headers)
    assert response.status_code == 401
    assert response.json() == {"error": "Invalid or expired token"}
    assert fake_auth.logout_calls == [VALID_TOKEN]


def test_logout_without_token_returns_401(
    client: TestClient, fake_auth
) -> None:
    response = client.post("/auth/logout")
    assert response.status_code == 401
    assert response.json() == {"error": "Access token required"}
    assert response.headers["www-authenticate"] == "Bearer"
    assert fake_auth.logout_calls == []


def test_logout_with_invalid_token_returns_401(
    client: TestClient, fake_auth
) -> None:
    response = client.post(
        "/auth/logout", headers={"Authorization": f"Bearer {INVALID_TOKEN}"}
    )
    assert response.status_code == 401
    assert response.json() == {"error": "Invalid or expired token"}
    assert fake_auth.logout_calls == []


def test_logout_with_expired_token_returns_401(
    client: TestClient, fake_auth
) -> None:
    response = client.post(
        "/auth/logout", headers={"Authorization": f"Bearer {EXPIRED_TOKEN}"}
    )
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert fake_auth.logout_calls == []


def test_logout_provider_failure_returns_503(
    client: TestClient, fake_auth, auth_headers: dict[str, str]
) -> None:
    fake_auth.logout_error = AuthServiceUnavailableError()
    response = client.post("/auth/logout", headers=auth_headers)
    assert response.status_code == 503
    assert response.json() == {
        "error": "Authentication service is temporarily unavailable."
    }
    assert fake_auth.logout_calls == [VALID_TOKEN]
