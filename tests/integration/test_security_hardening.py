from collections.abc import AsyncIterator

import httpx
import pytest

from app.main import MAX_BODY_SIZE
from app.schemas.pagination import MAX_PAGE

EXPECTED_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
}


async def test_oversized_body_is_rejected_before_authentication(
    anonymous_client: httpx.AsyncClient,
) -> None:
    response = await anonymous_client.post(
        "/webhooks/asaas",
        content=b"x" * (MAX_BODY_SIZE + 1),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413


async def test_oversized_body_without_content_length_is_rejected(
    anonymous_client: httpx.AsyncClient,
) -> None:
    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(3):
            yield b"x" * (MAX_BODY_SIZE // 2)

    response = await anonymous_client.post(
        "/webhooks/asaas", content=chunks(), headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 413


async def test_body_within_limit_is_accepted(anonymous_client: httpx.AsyncClient) -> None:
    payload = '{"id": "evt_1", "event": "X", "padding": "' + "x" * 100_000 + '"}'

    response = await anonymous_client.post(
        "/webhooks/asaas", content=payload, headers={"Content-Type": "application/json"}
    )

    # Passou do limite de tamanho e parou na autenticação, como qualquer chamada sem token.
    assert response.status_code == 401


@pytest.mark.parametrize("page", [MAX_PAGE + 1, 2**63, 10**30])
async def test_huge_page_number_returns_422(client: httpx.AsyncClient, page: int) -> None:
    response = await client.get("/payments", params={"page": page})

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "page"


async def test_max_page_number_is_accepted(client: httpx.AsyncClient) -> None:
    response = await client.get("/payments", params={"page": MAX_PAGE})

    assert response.status_code == 200
    assert response.json()["items"] == []


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/health"), ("GET", "/docs"), ("GET", "/products"), ("GET", "/nao-existe")],
    ids=["json", "html-do-swagger", "erro-401", "erro-404"],
)
async def test_security_headers_on_every_response(
    anonymous_client: httpx.AsyncClient, method: str, path: str
) -> None:
    response = await anonymous_client.request(method, path)

    for name, value in EXPECTED_HEADERS.items():
        assert response.headers[name] == value


async def test_cross_origin_requests_are_not_allowed(
    anonymous_client: httpx.AsyncClient,
) -> None:
    response = await anonymous_client.options(
        "/payments",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )

    assert "access-control-allow-origin" not in response.headers
