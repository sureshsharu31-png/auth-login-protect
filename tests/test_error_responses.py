"""Checks that framework errors also use the JSON error shape."""

from fastapi.testclient import TestClient


def test_unknown_route_returns_json_404(client: TestClient) -> None:
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {"error": "Not Found"}


def test_wrong_method_returns_json_405(client: TestClient) -> None:
    response = client.get("/auth/login")
    assert response.status_code == 405
    assert response.json() == {"error": "Method Not Allowed"}


def test_malformed_json_returns_json_422(client: TestClient) -> None:
    response = client.post(
        "/auth/login",
        content="{not-json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "Validation failed"
    assert body["details"][0]["field"].startswith("body")
