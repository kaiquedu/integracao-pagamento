import uuid
from typing import Any

import httpx
import respx

VALID_CPF = "52998224725"

QR_CODE = {
    "encodedImage": "iVBORw0KGgo=",
    "payload": "00020101021226730014br.gov.bcb.pix",
    "expirationDate": "2026-12-10 23:59:59",
}


async def create_product(client: httpx.AsyncClient, price_cents: int = 4990) -> dict[str, Any]:
    response = await client.post(
        "/products", json={"name": "Ebook Python", "price_cents": price_cents}
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_order(client: httpx.AsyncClient, cpf: str = VALID_CPF) -> dict[str, Any]:
    product = await create_product(client)
    response = await client.post(
        "/orders",
        json={
            "customer": {"name": "Ana Souza", "email": "ana@example.com", "cpf": cpf},
            "product_id": product["id"],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def post_payment(
    client: httpx.AsyncClient, order_id: str, method: str = "PIX", key: str | None = None
) -> httpx.Response:
    return await client.post(
        "/payments",
        json={"order_id": order_id, "method": method},
        headers={"Idempotency-Key": key or str(uuid.uuid4())},
    )


def mock_asaas_success(asaas: respx.MockRouter, charge_id: str = "pay_1") -> dict[str, respx.Route]:
    return {
        "customer": asaas.post("/customers").respond(200, json={"id": "cus_1"}),
        "charge": asaas.post("/payments").respond(
            200,
            json={
                "id": charge_id,
                "status": "PENDING",
                "invoiceUrl": f"https://asaas.test/i/{charge_id}",
            },
        ),
        "qr_code": asaas.get(f"/payments/{charge_id}/pixQrCode").respond(200, json=QR_CODE),
    }
