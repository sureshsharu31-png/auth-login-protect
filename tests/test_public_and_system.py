"""Checks for open system and public endpoints."""

from fastapi.testclient import TestClient


def test_root_reports_service_links(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "name": "Auth Login & Protect API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }


def test_health_check(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_public_info_needs_no_token(client: TestClient, fake_auth) -> None:
    response = client.get("/public/info")
    assert response.status_code == 200
    assert response.json() == {"message": "Welcome stranger! This info is public."}
    assert fake_auth.verify_calls == []


def test_public_info_ignores_an_invalid_token(client: TestClient) -> None:
    response = client.get(
        "/public/info", headers={"Authorization": "Bearer invalid-token"}
    )
    assert response.status_code == 200
