"""Bearer-token compatibility needed by OpenAI-compatible gateways."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_bearer_token_is_accepted(client: TestClient) -> None:
    response = client.get(
        "/models", headers={"Authorization": "Bearer aegis-client-demo"}
    )
    assert response.status_code == 200


def test_malformed_authorization_is_rejected(client: TestClient) -> None:
    assert client.get("/models", headers={"Authorization": "Basic abc"}).status_code == 401
    assert client.get("/models", headers={"Authorization": "Bearer"}).status_code == 401


def test_x_api_key_takes_precedence(client: TestClient) -> None:
    response = client.get(
        "/models",
        headers={
            "X-API-Key": "aegis-admin-demo",
            "Authorization": "Bearer invalid-key",
        },
    )
    assert response.status_code == 200
