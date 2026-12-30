"""Login route tests."""

from fastapi.testclient import TestClient

from app.exceptions import (
    AuthServiceUnavailableError,
    EmailNotConfirmedError,
    InvalidCredentialsError,
    RateLimitError,
)
from tests.conftest import PASSWORD, USER_EMAIL

VALID_LOGIN = {"email": USER_EMAIL, "password": PASSWORD}


def test_login_returns_200_and_tokens(client: TestClient, fake_auth) -> None:
    response = client.post("/auth/login", json=VALID_LOGIN)
    assert response.status_code == 200
    body = response.json()
    assert body["access_token"] == "valid-token"
    assert body["refresh_token"] == "refresh-token"
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 3600
    assert body["expires_at"] == 4102444800
    assert body["user"]["id"] == fake_auth.user.id
    assert body["user"]["email"] == USER_EMAIL
    assert fake_auth.login_calls == [{"email": USER_EMAIL, "password": PASSWORD}]


def test_login_password_is_not_echoed(client: TestClient) -> None:
    response = client.post("/auth/login", json=VALID_LOGIN)
    assert response.status_code == 200
    assert PASSWORD not in response.text


def test_wrong_password_returns_401(client: TestClient, fake_auth) -> None:
    fake_auth.login_error = InvalidCredentialsError()
    response = client.post(
        "/auth/login", json={"email": USER_EMAIL, "password": "WrongPassword1"}
    )
    assert response.status_code == 401
    assert response.json() == {"error": "Invalid login credentials"}


def test_unknown_email_returns_401(client: TestClient) -> None:
    response = client.post(
        "/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}
    )
    assert response.status_code == 401
    assert response.json() == {"error": "Invalid login credentials"}


def test_unconfirmed_email_returns_403(client: TestClient, fake_auth) -> None:
    fake_auth.login_error = EmailNotConfirmedError()
    response = client.post("/auth/login", json=VALID_LOGIN)
    assert response.status_code == 403
    assert "confirm" in response.json()["error"].lower()


def test_login_rate_limit_returns_429(client: TestClient, fake_auth) -> None:
    fake_auth.login_error = RateLimitError()
    response = client.post("/auth/login", json=VALID_LOGIN)
    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"


def test_login_unavailable_returns_503(client: TestClient, fake_auth) -> None:
    fake_auth.login_error = AuthServiceUnavailableError()
    response = client.post("/auth/login", json=VALID_LOGIN)
    assert response.status_code == 503
    assert "temporarily unavailable" in response.json()["error"].lower()


def test_login_rejects_invalid_email(client: TestClient, fake_auth) -> None:
    response = client.post(
        "/auth/login", json={"email": "bad", "password": PASSWORD}
    )
    assert response.status_code == 422
    assert any(
        item["field"] == "body.email" for item in response.json()["details"]
    )
    assert fake_auth.login_calls == []


def test_login_rejects_empty_password(client: TestClient, fake_auth) -> None:
    response = client.post(
        "/auth/login", json={"email": USER_EMAIL, "password": ""}
    )
    assert response.status_code == 422
    assert any(
        item["field"] == "body.password" for item in response.json()["details"]
    )
    assert fake_auth.login_calls == []


def test_login_requires_both_fields(client: TestClient, fake_auth) -> None:
    response = client.post("/auth/login", json={"email": USER_EMAIL})
    assert response.status_code == 422
    assert fake_auth.login_calls == []
