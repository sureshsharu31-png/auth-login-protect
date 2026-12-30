"""Profile and dashboard protection tests."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import (
    EXPIRED_TOKEN,
    INVALID_TOKEN,
    UNAVAILABLE_TOKEN,
    USER_ID,
)

PROTECTED_PATHS = ["/protected/profile", "/protected/dashboard"]


def test_profile_returns_verified_user(
    client: TestClient, fake_auth, auth_headers: dict[str, str]
) -> None:
    response = client.get("/protected/profile", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == USER_ID
    assert body["email"] == "ada@example.com"
    assert body["user_metadata"] == {"display_name": "Ada"}
    assert fake_auth.verify_calls == ["valid-token"]


def test_dashboard_returns_welcome_message(
    client: TestClient, fake_auth, auth_headers: dict[str, str]
) -> None:
    response = client.get("/protected/dashboard", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {
        "message": "Welcome to your personal dashboard, ada@example.com!",
        "status": "authenticated",
    }
    assert fake_auth.verify_calls == ["valid-token"]


@pytest.mark.parametrize("path", PROTECTED_PATHS)
def test_missing_token_returns_401(
    client: TestClient, fake_auth, path: str
) -> None:
    response = client.get(path)
    assert response.status_code == 401
    assert response.json() == {"error": "Access token required"}
    assert response.headers["www-authenticate"] == "Bearer"
    assert fake_auth.verify_calls == []


@pytest.mark.parametrize(
    "header",
    [
        "Basic dXNlcjpwYXNz",
        "Bearer",
        "Bearer    ",
        "Token valid-token",
    ],
)
@pytest.mark.parametrize("path", PROTECTED_PATHS)
def test_bad_authorization_header_returns_token_required(
    client: TestClient, fake_auth, path: str, header: str
) -> None:
    response = client.get(path, headers={"Authorization": header})
    assert response.status_code == 401
    assert response.json() == {"error": "Access token required"}
    assert response.headers["www-authenticate"] == "Bearer"
    assert fake_auth.verify_calls == []


@pytest.mark.parametrize("token", [INVALID_TOKEN, EXPIRED_TOKEN, "not-a-jwt"])
@pytest.mark.parametrize("path", PROTECTED_PATHS)
def test_invalid_or_expired_token_returns_401(
    client: TestClient, fake_auth, path: str, token: str
) -> None:
    response = client.get(path, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json() == {"error": "Invalid or expired token"}
    assert response.headers["www-authenticate"] == "Bearer"
    assert fake_auth.verify_calls == [token]


@pytest.mark.parametrize("path", PROTECTED_PATHS)
def test_auth_service_unavailable_returns_503(
    client: TestClient, fake_auth, path: str
) -> None:
    response = client.get(
        path, headers={"Authorization": f"Bearer {UNAVAILABLE_TOKEN}"}
    )
    assert response.status_code == 503
    assert response.json() == {
        "error": "Authentication service is temporarily unavailable."
    }
    assert fake_auth.verify_calls == [UNAVAILABLE_TOKEN]


def test_token_is_verified_for_every_protected_request(
    client: TestClient, fake_auth, auth_headers: dict[str, str]
) -> None:
    assert client.get("/protected/profile", headers=auth_headers).status_code == 200
    assert client.get("/protected/dashboard", headers=auth_headers).status_code == 200
    assert fake_auth.verify_calls == ["valid-token", "valid-token"]
