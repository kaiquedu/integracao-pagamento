import uuid

import httpx
import pytest

from tests.integration.helpers import create_product


async def test_create_and_get_product(client: httpx.AsyncClient) -> None:
    product = await create_product(client, price_cents=4990)

    response = await client.get(f"/products/{product['id']}")

    assert response.status_code == 200
    assert response.json()["price_cents"] == 4990
    assert response.json()["active"] is True


async def test_list_products(client: httpx.AsyncClient) -> None:
    await create_product(client)
    await create_product(client)

    response = await client.get("/products")

    assert response.status_code == 200
    assert len(response.json()["items"]) == 2


@pytest.mark.parametrize(
    "price",
    [499, 0, -100, 19.9, "4990", 100_000_001],
    ids=["abaixo-do-minimo", "zero", "negativo", "float", "string", "acima-do-maximo"],
)
async def test_invalid_price_is_rejected(client: httpx.AsyncClient, price: object) -> None:
    response = await client.post("/products", json={"name": "Ebook", "price_cents": price})

    assert response.status_code == 422


async def test_blank_name_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.post("/products", json={"name": "   ", "price_cents": 4990})

    assert response.status_code == 422


async def test_unknown_product_returns_404(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/products/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
