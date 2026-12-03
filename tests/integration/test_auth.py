import uuid

import httpx
import pytest

from tests.integration.conftest import API_KEY

PROTECTED_ROUTES = [
    ("POST", "/products"),
    ("GET", "/products"),
    ("GET", f"/products/{uuid.uuid4()}"),
    ("POST", "/orders"),
    ("GET", f"/orders/{uuid.uuid4()}"),
    ("POST", "/payments"),
    ("GET", f"/payments/{uuid.uuid4()}"),
    ("POST", f"/payments/{uuid.uuid4()}/cancel"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED_ROUTES)
@pytest.mark.parametrize(
    "api_key", [None, "", "chave-errada", API_KEY[:-1]], ids=["ausente", "vazia", "errada", "curta"]
)
async def test_protected_routes_require_api_key(
    anonymous_client: httpx.AsyncClient, method: str, path: str, api_key: str | None
) -> None:
    headers = {"X-API-Key": api_key} if api_key is not None else {}

    response = await anonymous_client.request(method, path, json={}, headers=headers)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


async def test_api_key_is_checked_before_body_validation(
    anonymous_client: httpx.AsyncClient,
) -> None:
    response = await anonymous_client.post("/products", json={"campo": "invalido"})

    assert response.status_code == 401


@pytest.mark.parametrize("path", ["/health", "/docs", "/openapi.json"])
async def test_public_routes_do_not_require_api_key(
    anonymous_client: httpx.AsyncClient, path: str
) -> None:
    response = await anonymous_client.get(path)

    assert response.status_code == 200


async def test_webhook_uses_its_own_token_instead_of_api_key(
    anonymous_client: httpx.AsyncClient,
) -> None:
    # Sem X-API-Key e sem token do webhook: o erro é o do webhook, não o da API key.
    response = await anonymous_client.post("/webhooks/asaas", json={"id": "evt_1", "event": "X"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_WEBHOOK_TOKEN"


async def test_swagger_documents_api_key_security(anonymous_client: httpx.AsyncClient) -> None:
    spec = (await anonymous_client.get("/openapi.json")).json()

    assert spec["components"]["securitySchemes"]["APIKeyHeader"] == {
        "type": "apiKey",
        "in": "header",
        "name": "X-API-Key",
        "description": "Chave definida em API_KEY no .env.",
    }
    assert spec["paths"]["/payments"]["post"]["security"] == [{"APIKeyHeader": []}]
    assert "security" not in spec["paths"]["/health"]["get"]
    assert "security" not in spec["paths"]["/webhooks/asaas"]["post"]
