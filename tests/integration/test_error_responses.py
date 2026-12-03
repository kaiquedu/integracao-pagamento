import logging
import uuid

import httpx
import pytest

from app.api.dependencies import get_gateway
from app.main import app
from tests.integration.conftest import API_KEY
from tests.integration.helpers import create_order


def assert_error_format(body: dict, code: str) -> None:
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["code"] == code
    assert body["error"]["message"]


async def test_validation_error_lists_fields_without_echoing_input(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post(
        "/orders",
        json={
            "customer": {"name": "Ana", "email": "ana@example.com", "cpf": "12345678900"},
            "product_id": "nao-e-uuid",
        },
    )

    assert response.status_code == 422
    body = response.json()
    assert_error_format(body, "VALIDATION_ERROR")
    fields = {detail["field"]: detail["message"] for detail in body["error"]["details"]}
    assert fields["customer.cpf"] == "CPF inválido."
    assert "product_id" in fields
    assert "12345678900" not in response.text


async def test_missing_required_field(client: httpx.AsyncClient) -> None:
    response = await client.post("/products", json={"name": "Ebook"})

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "price_cents"
    assert response.json()["error"]["details"][0]["type"] == "missing"


async def test_malformed_json_returns_400(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/products", content=b'{"name": "Ebook",', headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 400
    assert_error_format(response.json(), "MALFORMED_JSON")


@pytest.mark.parametrize(
    "headers",
    [{}, {"Idempotency-Key": ""}, {"Idempotency-Key": "x" * 101}],
    ids=["ausente", "vazio", "longo"],
)
async def test_invalid_idempotency_key_returns_400(
    client: httpx.AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.post(
        "/payments", json={"order_id": str(uuid.uuid4()), "method": "PIX"}, headers=headers
    )

    assert response.status_code == 400
    assert_error_format(response.json(), "INVALID_HEADER")
    assert "Idempotency-Key" in response.json()["error"]["message"]


async def test_invalid_payment_method_returns_422(client: httpx.AsyncClient) -> None:
    order = await create_order(client)

    response = await client.post(
        "/payments",
        json={"order_id": order["id"], "method": "CREDIT_CARD"},
        headers={"Idempotency-Key": "chave-1"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "method"


async def test_invalid_uuid_in_path_returns_422(client: httpx.AsyncClient) -> None:
    response = await client.get("/payments/123")

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "payment_id"


async def test_unknown_route_returns_404_in_standard_format(client: httpx.AsyncClient) -> None:
    response = await client.get("/nao-existe")

    assert response.status_code == 404
    assert_error_format(response.json(), "NOT_FOUND")


async def test_wrong_method_returns_405_in_standard_format(client: httpx.AsyncClient) -> None:
    response = await client.delete("/products")

    assert response.status_code == 405
    assert_error_format(response.json(), "METHOD_NOT_ALLOWED")


class BrokenGateway:
    name = "broken"

    async def create_customer(self, data: object) -> str:
        raise RuntimeError("falha interna com dado sensivel 52998224725")


async def test_unexpected_error_returns_500_without_details(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    order = await create_order(client)
    app.dependency_overrides[get_gateway] = lambda: BrokenGateway()
    # raise_app_exceptions=False: deixa o handler de 500 responder em vez de o erro
    # subir direto para o teste.
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)

    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"X-API-Key": API_KEY}
    ) as raw_client:
        response = await raw_client.post(
            "/payments",
            json={"order_id": order["id"], "method": "PIX"},
            headers={"Idempotency-Key": "chave-1"},
        )

    assert response.status_code == 500
    assert_error_format(response.json(), "INTERNAL_ERROR")
    assert "RuntimeError" not in response.text
    assert "52998224725" not in response.text
    logged = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert logged and logged[-1].exc_info is not None
