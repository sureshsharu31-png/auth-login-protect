"""Stage 5 checks for Swagger UI and the OpenAPI Bearer scheme."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def openapi(client: TestClient) -> dict:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    return response.json()


def test_swagger_ui_is_available(client: TestClient) -> None:
    response = client.get("/docs")
    assert response.status_code == 200
    assert "swagger-ui" in response.text.lower()
    assert "/openapi.json" in response.text


def test_bearer_security_scheme_is_declared(openapi: dict) -> None:
    schemes = openapi["components"]["securitySchemes"]
    assert schemes["BearerAuth"]["type"] == "http"
    assert schemes["BearerAuth"]["scheme"] == "bearer"
    assert schemes["BearerAuth"]["bearerFormat"] == "JWT"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/protected/profile"),
        ("get", "/protected/dashboard"),
        ("post", "/auth/logout"),
    ],
)
def test_secured_operations_require_bearer_auth(
    openapi: dict, method: str, path: str
) -> None:
    operation = openapi["paths"][path][method]
    assert {"BearerAuth": []} in operation["security"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/"),
        ("get", "/health"),
        ("get", "/public/info"),
        ("post", "/auth/signup"),
        ("post", "/auth/login"),
    ],
)
def test_open_operations_do_not_require_bearer_auth(
    openapi: dict, method: str, path: str
) -> None:
    operation = openapi["paths"][path][method]
    assert "security" not in operation


def test_all_assignment_paths_are_documented(openapi: dict) -> None:
    expected = {
        ("post", "/auth/signup"),
        ("post", "/auth/login"),
        ("post", "/auth/logout"),
        ("get", "/public/info"),
        ("get", "/protected/profile"),
        ("get", "/protected/dashboard"),
    }
    documented = {
        (method, path)
        for path, methods in openapi["paths"].items()
        for method in methods
        if method in {"get", "post", "put", "patch", "delete"}
    }
    assert expected <= documented


def test_docs_describe_the_authorize_flow(openapi: dict) -> None:
    description = openapi["info"]["description"].lower()
    assert "authorize" in description
    assert "bearerauth" in description


def test_logout_documents_204_without_a_body(openapi: dict) -> None:
    response = openapi["paths"]["/auth/logout"]["post"]["responses"]["204"]
    assert "content" not in response
