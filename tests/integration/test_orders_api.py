import uuid

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Customer, Product
from tests.integration.helpers import VALID_CPF, create_order, create_product


async def test_create_order_copies_price_and_masks_cpf(client: httpx.AsyncClient) -> None:
    order = await create_order(client, cpf="529.982.247-25")

    assert order["amount_cents"] == 4990
    assert order["customer"]["cpf"] == "***.982.247-**"
    assert order["payments"] == []

    response = await client.get(f"/orders/{order['id']}")
    assert response.status_code == 200
    assert response.json()["id"] == order["id"]


async def test_same_cpf_reuses_customer(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    first = await create_order(client)
    second = await create_order(client)

    assert first["customer"]["id"] == second["customer"]["id"]
    async with session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Customer)) == 1


@pytest.mark.parametrize("cpf", ["12345678900", "11111111111", "123", "abc"])
async def test_invalid_cpf_is_rejected(client: httpx.AsyncClient, cpf: str) -> None:
    product = await create_product(client)

    response = await client.post(
        "/orders",
        json={
            "customer": {"name": "Ana", "email": "ana@example.com", "cpf": cpf},
            "product_id": product["id"],
        },
    )

    assert response.status_code == 422


async def test_invalid_email_is_rejected(client: httpx.AsyncClient) -> None:
    product = await create_product(client)

    response = await client.post(
        "/orders",
        json={
            "customer": {"name": "Ana", "email": "nao-e-email", "cpf": VALID_CPF},
            "product_id": product["id"],
        },
    )

    assert response.status_code == 422


async def test_unknown_product_returns_404(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/orders",
        json={
            "customer": {"name": "Ana", "email": "ana@example.com", "cpf": VALID_CPF},
            "product_id": str(uuid.uuid4()),
        },
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PRODUCT_NOT_FOUND"


async def test_inactive_product_returns_409(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    product = await create_product(client)
    async with session_factory() as session:
        await session.execute(update(Product).values(active=False))
        await session.commit()

    response = await client.post(
        "/orders",
        json={
            "customer": {"name": "Ana", "email": "ana@example.com", "cpf": VALID_CPF},
            "product_id": product["id"],
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PRODUCT_INACTIVE"


async def test_unknown_order_returns_404(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/orders/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ORDER_NOT_FOUND"
