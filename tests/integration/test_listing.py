import uuid
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.payment_method import PaymentMethod
from app.domain.payment_status import PaymentStatus
from app.models import Payment
from tests.integration.helpers import create_order, create_product

BASE_TIME = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


async def insert_payments(
    session_factory: async_sessionmaker[AsyncSession],
    order_id: str,
    statuses: list[PaymentStatus],
) -> list[uuid.UUID]:
    # Um pagamento por dia a partir de BASE_TIME, para os filtros de período terem como cortar.
    ids = []
    async with session_factory() as session:
        for day, status in enumerate(statuses):
            payment = Payment(
                id=uuid.uuid4(),
                order_id=uuid.UUID(order_id),
                method=PaymentMethod.PIX,
                status=status,
                amount_cents=4990,
                gateway="asaas",
                idempotency_key=str(uuid.uuid4()),
                request_hash="0" * 64,
                due_date=date(2026, 12, 10),
                created_at=BASE_TIME + timedelta(days=day),
            )
            session.add(payment)
            ids.append(payment.id)
        await session.commit()
    return ids


@pytest.fixture
async def payment_ids(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> list[uuid.UUID]:
    order = await create_order(client)
    statuses = [
        PaymentStatus.PAID,
        PaymentStatus.PENDING,
        PaymentStatus.CANCELED,
        PaymentStatus.PAID,
        PaymentStatus.FAILED,
    ]
    return await insert_payments(session_factory, order["id"], statuses)


def ids_of(response: httpx.Response) -> list[str]:
    return [item["id"] for item in response.json()["items"]]


async def test_lists_newest_first_with_page_info(
    client: httpx.AsyncClient, payment_ids: list[uuid.UUID]
) -> None:
    response = await client.get("/payments")

    assert response.status_code == 200
    body = response.json()
    assert ids_of(response) == [str(payment_id) for payment_id in reversed(payment_ids)]
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["total"] == 5
    assert body["total_pages"] == 1


async def test_pagination_splits_results_without_repeating(
    client: httpx.AsyncClient, payment_ids: list[uuid.UUID]
) -> None:
    pages = [
        await client.get("/payments", params={"page": page, "page_size": 2}) for page in (1, 2, 3)
    ]

    assert [len(ids_of(page)) for page in pages] == [2, 2, 1]
    all_ids = [item for page in pages for item in ids_of(page)]
    assert sorted(all_ids) == sorted(str(payment_id) for payment_id in payment_ids)
    assert pages[0].json()["total_pages"] == 3


async def test_page_beyond_the_last_is_empty(
    client: httpx.AsyncClient, payment_ids: list[uuid.UUID]
) -> None:
    response = await client.get("/payments", params={"page": 10})

    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 5


async def test_filter_by_one_status(
    client: httpx.AsyncClient, payment_ids: list[uuid.UUID]
) -> None:
    response = await client.get("/payments", params={"status": "PAID"})

    assert {item["status"] for item in response.json()["items"]} == {"PAID"}
    assert response.json()["total"] == 2


async def test_filter_by_several_statuses(
    client: httpx.AsyncClient, payment_ids: list[uuid.UUID]
) -> None:
    response = await client.get("/payments", params=[("status", "PAID"), ("status", "PENDING")])

    assert response.json()["total"] == 3


async def test_filter_by_period(client: httpx.AsyncClient, payment_ids: list[uuid.UUID]) -> None:
    # Do dia 2 (inclusive) ao dia 4 (exclusivo): pagamentos dos índices 1 e 2.
    response = await client.get(
        "/payments",
        params={
            "created_from": (BASE_TIME + timedelta(days=1)).isoformat(),
            "created_to": (BASE_TIME + timedelta(days=3)).isoformat(),
        },
    )

    assert ids_of(response) == [str(payment_ids[2]), str(payment_ids[1])]


async def test_filters_combine(client: httpx.AsyncClient, payment_ids: list[uuid.UUID]) -> None:
    response = await client.get(
        "/payments",
        params={"status": "PAID", "created_from": (BASE_TIME + timedelta(days=1)).isoformat()},
    )

    assert ids_of(response) == [str(payment_ids[3])]


async def test_period_accepts_other_timezones(
    client: httpx.AsyncClient, payment_ids: list[uuid.UUID]
) -> None:
    # 09:00 em Brasília é 12:00 UTC: o primeiro pagamento entra no filtro.
    response = await client.get("/payments", params={"created_from": "2026-12-01T09:00:00-03:00"})

    assert response.json()["total"] == 5


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"page": 0}, "page"),
        ({"page_size": 0}, "page_size"),
        ({"page_size": 101}, "page_size"),
        ({"status": "PAGO"}, "status.0"),
        ({"created_from": "2026-12-01T00:00:00"}, "created_from"),
        ({"created_from": "ontem"}, "created_from"),
    ],
    ids=["page-zero", "page-size-zero", "page-size-grande", "status", "sem-fuso", "data-invalida"],
)
async def test_invalid_filters_return_422(
    client: httpx.AsyncClient, params: dict, field: str
) -> None:
    response = await client.get("/payments", params=params)

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == field


async def test_inverted_period_returns_422(client: httpx.AsyncClient) -> None:
    response = await client.get(
        "/payments",
        params={"created_from": "2026-12-05T00:00:00Z", "created_to": "2026-12-01T00:00:00Z"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["message"] == (
        "created_from deve ser anterior a created_to."
    )


async def test_empty_list(client: httpx.AsyncClient) -> None:
    response = await client.get("/payments")

    assert response.json() == {
        "items": [],
        "page": 1,
        "page_size": 20,
        "total": 0,
        "total_pages": 0,
    }


async def test_products_are_paginated(client: httpx.AsyncClient) -> None:
    created = [await create_product(client) for _ in range(3)]

    first = await client.get("/products", params={"page_size": 2})
    second = await client.get("/products", params={"page_size": 2, "page": 2})

    assert ids_of(first) == [created[0]["id"], created[1]["id"]]
    assert ids_of(second) == [created[2]["id"]]
    assert first.json()["total"] == 3
