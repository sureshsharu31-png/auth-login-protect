"""Signup route tests."""

from fastapi.testclient import TestClient

from app.exceptions import (
    AuthServiceUnavailableError,
    EmailAlreadyRegisteredError,
    RateLimitError,
    SignupFailedError,
    WeakPasswordError,
)
from tests.conftest import PASSWORD, USER_EMAIL

VALID_SIGNUP = {"email": USER_EMAIL, "password": PASSWORD}


def test_signup_returns_201_and_session(client: TestClient, fake_auth) -> None:
    response = client.post(
        "/auth/signup",
        json={**VALID_SIGNUP, "metadata": {"display_name": "Ada"}},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["message"] == (
        "Signup successful. Use the access token to call protected endpoints."
    )
    assert body["user"]["email"] == USER_EMAIL
    assert body["user"]["user_metadata"] == {"display_name": "Ada"}
    assert body["session"] == {
        "access_token": "valid-token",
        "refresh_token": "refresh-token",
        "token_type": "bearer",
        "expires_in": 3600,
        "expires_at": 4102444800,
    }
    assert fake_auth.signup_calls == [
        {"email": USER_EMAIL, "password": PASSWORD, "metadata": {"display_name": "Ada"}}
    ]


def test_signup_response_never_contains_the_password(client: TestClient) -> None:
    response = client.post("/auth/signup", json=VALID_SIGNUP)
    assert response.status_code == 201
    assert PASSWORD not in response.text
    assert "password" not in response.json()


def test_signup_without_session_when_email_confirmation_is_required(
    client: TestClient, fake_auth
) -> None:
    fake_auth.session_on_signup = False
    response = client.post("/auth/signup", json=VALID_SIGNUP)
    assert response.status_code == 201
    body = response.json()
    assert body["session"] is None
    assert "confirm" in body["message"].lower()
    assert body["user"]["email"] == USER_EMAIL


def test_signup_without_metadata_sends_no_options(client: TestClient, fake_auth) -> None:
    response = client.post("/auth/signup", json=VALID_SIGNUP)
    assert response.status_code == 201
    assert fake_auth.signup_calls[0]["metadata"] is None


def test_duplicate_email_returns_409(client: TestClient, fake_auth) -> None:
    fake_auth.signup_error = EmailAlreadyRegisteredError()
    response = client.post("/auth/signup", json=VALID_SIGNUP)
    assert response.status_code == 409
    assert response.json() == {"error": "An account with this email already exists."}


def test_signup_provider_rejection_returns_400(client: TestClient, fake_auth) -> None:
    fake_auth.signup_error = SignupFailedError()
    response = client.post("/auth/signup", json=VALID_SIGNUP)
    assert response.status_code == 400
    assert response.json() == {"error": "Signup failed. Check the input and try again."}


def test_signup_weak_password_returns_422(client: TestClient, fake_auth) -> None:
    fake_auth.signup_error = WeakPasswordError()
    response = client.post("/auth/signup", json=VALID_SIGNUP)
    assert response.status_code == 422
    assert "password" in response.json()["error"].lower()


def test_signup_rate_limit_returns_429(client: TestClient, fake_auth) -> None:
    fake_auth.signup_error = RateLimitError()
    response = client.post("/auth/signup", json=VALID_SIGNUP)
    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"
    assert response.json() == {"error": "Too many requests. Try again later."}


def test_signup_unavailable_returns_503(client: TestClient, fake_auth) -> None:
    fake_auth.signup_error = AuthServiceUnavailableError()
    response = client.post("/auth/signup", json=VALID_SIGNUP)
    assert response.status_code == 503
    assert "temporarily unavailable" in response.json()["error"].lower()


def test_signup_rejects_invalid_email(client: TestClient, fake_auth) -> None:
    response = client.post(
        "/auth/signup", json={"email": "not-an-email", "password": PASSWORD}
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "Validation failed"
    assert any(item["field"] == "body.email" for item in body["details"])
    assert fake_auth.signup_calls == []


def test_signup_rejects_short_password(client: TestClient, fake_auth) -> None:
    response = client.post(
        "/auth/signup", json={"email": USER_EMAIL, "password": "short"}
    )
    assert response.status_code == 422
    assert any(
        item["field"] == "body.password" for item in response.json()["details"]
    )
    assert fake_auth.signup_calls == []


def test_signup_rejects_blank_password(client: TestClient, fake_auth) -> None:
    response = client.post(
        "/auth/signup", json={"email": USER_EMAIL, "password": " " * 8}
    )
    assert response.status_code == 422
    assert "blank" in response.text.lower()
    assert fake_auth.signup_calls == []


def test_signup_requires_email_and_password(client: TestClient) -> None:
    response = client.post("/auth/signup", json={})
    assert response.status_code == 422
    fields = {item["field"] for item in response.json()["details"]}
    assert {"body.email", "body.password"} <= fields


def test_signup_rejects_extra_fields(client: TestClient) -> None:
    response = client.post(
        "/auth/signup", json={**VALID_SIGNUP, "is_admin": True}
    )
    assert response.status_code == 422
    assert any(
        item["field"] == "body.is_admin" for item in response.json()["details"]
    )


def test_signup_validates_metadata(client: TestClient, fake_auth) -> None:
    response = client.post(
        "/auth/signup", json={**VALID_SIGNUP, "metadata": {"x": "y" * 501}}
    )
    assert response.status_code == 422
    assert fake_auth.signup_calls == []
