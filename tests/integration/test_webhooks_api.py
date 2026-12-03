import asyncio
import os
import uuid
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.payment_status import PaymentStatus
from app.models import Payment, WebhookEvent, WebhookEventResult
from tests.integration.helpers import create_order, mock_asaas_success, post_payment

WEBHOOK_TOKEN = os.environ["ASAAS_WEBHOOK_TOKEN"]


def asaas_event(event_type: str, charge_id: str = "pay_1", event_id: str | None = None) -> dict:
    return {
        "id": event_id or f"evt_{uuid.uuid4().hex}",
        "event": event_type,
        "dateCreated": "2026-12-03 16:45:03",
        "payment": {"object": "payment", "id": charge_id, "status": "RECEIVED", "value": 49.9},
    }


async def send_webhook(
    client: httpx.AsyncClient, payload: Any, token: str | None = WEBHOOK_TOKEN
) -> httpx.Response:
    headers = {"asaas-access-token": token} if token is not None else {}
    return await client.post("/webhooks/asaas", json=payload, headers=headers)


@pytest.fixture
async def payment_id(client: httpx.AsyncClient, asaas: respx.MockRouter) -> uuid.UUID:
    mock_asaas_success(asaas, charge_id="pay_1")
    order = await create_order(client)
    response = await post_payment(client, order["id"])
    return uuid.UUID(response.json()["id"])


async def get_status(
    session_factory: async_sessionmaker[AsyncSession], payment_id: uuid.UUID
) -> Payment:
    async with session_factory() as session:
        payment = await session.get(Payment, payment_id)
        assert payment is not None
        return payment


async def stored_events(session_factory: async_sessionmaker[AsyncSession]) -> list[WebhookEvent]:
    async with session_factory() as session:
        return list((await session.scalars(select(WebhookEvent))).all())


async def test_payment_received_marks_payment_as_paid(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    payment_id: uuid.UUID,
) -> None:
    payload = asaas_event("PAYMENT_RECEIVED")

    response = await send_webhook(client, payload)

    assert response.status_code == 200
    assert response.json() == {"received": True, "result": "PROCESSED"}
    payment = await get_status(session_factory, payment_id)
    assert payment.status == PaymentStatus.PAID
    assert payment.paid_at is not None
    [event] = await stored_events(session_factory)
    assert event.event_id == payload["id"]
    assert event.result == WebhookEventResult.PROCESSED
    assert event.payload["payment"]["value"] == 49.9


async def test_duplicate_event_is_processed_once(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    payment_id: uuid.UUID,
) -> None:
    payload = asaas_event("PAYMENT_RECEIVED")

    first = await send_webhook(client, payload)
    second = await send_webhook(client, payload)

    assert first.json()["result"] == "PROCESSED"
    assert second.status_code == 200
    assert second.json()["result"] == "DUPLICATE"
    assert len(await stored_events(session_factory)) == 1


async def test_concurrent_duplicates_are_processed_once(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    payment_id: uuid.UUID,
) -> None:
    payload = asaas_event("PAYMENT_RECEIVED")

    responses = await asyncio.gather(*(send_webhook(client, payload) for _ in range(5)))

    results = sorted(response.json()["result"] for response in responses)
    assert results == ["DUPLICATE"] * 4 + ["PROCESSED"]
    assert len(await stored_events(session_factory)) == 1


async def test_confirmed_then_received_keeps_paid(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    payment_id: uuid.UUID,
) -> None:
    await send_webhook(client, asaas_event("PAYMENT_CONFIRMED"))
    paid_at = (await get_status(session_factory, payment_id)).paid_at

    response = await send_webhook(client, asaas_event("PAYMENT_RECEIVED"))

    assert response.json()["result"] == "PROCESSED"
    payment = await get_status(session_factory, payment_id)
    assert payment.status == PaymentStatus.PAID
    assert payment.paid_at == paid_at


async def test_overdue_then_received(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    payment_id: uuid.UUID,
) -> None:
    await send_webhook(client, asaas_event("PAYMENT_OVERDUE"))
    assert (await get_status(session_factory, payment_id)).status == PaymentStatus.EXPIRED

    await send_webhook(client, asaas_event("PAYMENT_RECEIVED"))

    assert (await get_status(session_factory, payment_id)).status == PaymentStatus.PAID


async def test_deleted_and_refunded_events(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    payment_id: uuid.UUID,
) -> None:
    await send_webhook(client, asaas_event("PAYMENT_RECEIVED"))
    await send_webhook(client, asaas_event("PAYMENT_REFUNDED"))
    assert (await get_status(session_factory, payment_id)).status == PaymentStatus.REFUNDED

    async with session_factory() as session:
        await session.execute(update(Payment).values(status=PaymentStatus.PENDING))
        await session.commit()
    await send_webhook(client, asaas_event("PAYMENT_DELETED"))
    assert (await get_status(session_factory, payment_id)).status == PaymentStatus.CANCELED


async def test_invalid_transition_returns_200_and_is_ignored(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    payment_id: uuid.UUID,
) -> None:
    await send_webhook(client, asaas_event("PAYMENT_RECEIVED"))

    # Evento atrasado: chegou depois do pagamento.
    response = await send_webhook(client, asaas_event("PAYMENT_OVERDUE"))

    assert response.status_code == 200
    assert response.json()["result"] == "IGNORED"
    assert (await get_status(session_factory, payment_id)).status == PaymentStatus.PAID
    results = {event.event_type: event.result for event in await stored_events(session_factory)}
    assert results["PAYMENT_OVERDUE"] == WebhookEventResult.IGNORED


@pytest.mark.parametrize("event_type", ["PAYMENT_CREATED", "PAYMENT_UPDATED", "OUTRO_EVENTO"])
async def test_events_that_do_not_change_status_are_ignored(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    payment_id: uuid.UUID,
    event_type: str,
) -> None:
    response = await send_webhook(client, asaas_event(event_type))

    assert response.json()["result"] == "IGNORED"
    assert (await get_status(session_factory, payment_id)).status == PaymentStatus.PENDING
    assert len(await stored_events(session_factory)) == 1


async def test_event_for_unknown_charge_is_ignored(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    response = await send_webhook(client, asaas_event("PAYMENT_RECEIVED", charge_id="pay_outro"))

    assert response.status_code == 200
    assert response.json()["result"] == "IGNORED"


async def test_event_without_payment_is_ignored(client: httpx.AsyncClient) -> None:
    payload = {"id": "evt_1", "event": "ACCESS_TOKEN_EXPIRING_SOON"}

    response = await send_webhook(client, payload)

    assert response.json()["result"] == "IGNORED"


@pytest.mark.parametrize(
    "token",
    [None, "", "token-errado", WEBHOOK_TOKEN[:-1], WEBHOOK_TOKEN + "x"],
    ids=["ausente", "vazio", "errado", "curto", "longo"],
)
async def test_invalid_token_returns_401_and_stores_nothing(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    payment_id: uuid.UUID,
    token: str | None,
) -> None:
    response = await send_webhook(client, asaas_event("PAYMENT_RECEIVED"), token=token)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_WEBHOOK_TOKEN"
    assert await stored_events(session_factory) == []
    assert (await get_status(session_factory, payment_id)).status == PaymentStatus.PENDING


async def test_invalid_token_is_checked_before_payload(client: httpx.AsyncClient) -> None:
    response = await send_webhook(client, {"sem": "campos"}, token="token-errado")

    assert response.status_code == 401


@pytest.mark.parametrize(
    "payload",
    [{"event": "PAYMENT_RECEIVED"}, {"id": "evt_1"}, {"id": "", "event": "X"}, ["lista"]],
    ids=["sem-id", "sem-event", "id-vazio", "lista"],
)
async def test_invalid_payload_returns_422_and_stores_nothing(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    payload: Any,
) -> None:
    response = await send_webhook(client, payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    async with session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(WebhookEvent)) == 0
