import asyncio
import json
import uuid

import httpx
import respx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.payment_status import PaymentStatus
from app.models import Customer, Payment
from tests.integration.helpers import QR_CODE, create_order, mock_asaas_success, post_payment


async def load_payment(
    session_factory: async_sessionmaker[AsyncSession], payment_id: str
) -> Payment:
    async with session_factory() as session:
        payment = await session.get(Payment, uuid.UUID(payment_id))
        assert payment is not None
        return payment


async def only_payment(session_factory: async_sessionmaker[AsyncSession]) -> Payment:
    async with session_factory() as session:
        return (await session.scalars(select(Payment))).one()


async def test_create_pix_payment(client: httpx.AsyncClient, asaas: respx.MockRouter) -> None:
    routes = mock_asaas_success(asaas)
    order = await create_order(client)

    response = await post_payment(client, order["id"], "PIX")

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "PENDING"
    assert body["amount_cents"] == 4990
    assert body["gateway_payment_id"] == "pay_1"
    assert body["pix"]["copy_paste"] == QR_CODE["payload"]
    assert body["pix"]["expires_at"] == "2026-12-11T02:59:59Z"
    charge_body = json.loads(routes["charge"].calls.last.request.content)
    assert charge_body["value"] == 49.9
    assert charge_body["billingType"] == "PIX"
    assert charge_body["externalReference"] == body["id"]


async def test_create_boleto_payment_skips_qr_code(
    client: httpx.AsyncClient, asaas: respx.MockRouter
) -> None:
    routes = mock_asaas_success(asaas)
    order = await create_order(client)

    response = await post_payment(client, order["id"], "BOLETO")

    assert response.status_code == 201
    assert response.json()["pix"] is None
    assert response.json()["invoice_url"] == "https://asaas.test/i/pay_1"
    assert not routes["qr_code"].called


async def test_gateway_customer_is_created_once(
    client: httpx.AsyncClient,
    asaas: respx.MockRouter,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    routes = mock_asaas_success(asaas)
    routes["charge"].side_effect = [
        httpx.Response(200, json={"id": "pay_1", "status": "PENDING"}),
        httpx.Response(200, json={"id": "pay_2", "status": "PENDING"}),
    ]
    first_order = await create_order(client)
    second_order = await create_order(client)

    await post_payment(client, first_order["id"], "BOLETO")
    await post_payment(client, second_order["id"], "BOLETO")

    assert routes["customer"].call_count == 1
    async with session_factory() as session:
        customer = (await session.scalars(select(Customer))).one()
        assert customer.gateway_customer_id == "cus_1"


async def test_same_idempotency_key_returns_existing_payment(
    client: httpx.AsyncClient, asaas: respx.MockRouter
) -> None:
    routes = mock_asaas_success(asaas)
    order = await create_order(client)

    first = await post_payment(client, order["id"], key="chave-1")
    second = await post_payment(client, order["id"], key="chave-1")

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.headers["Idempotent-Replayed"] == "true"
    assert second.json()["id"] == first.json()["id"]
    assert routes["charge"].call_count == 1


async def test_same_idempotency_key_with_other_body_returns_422(
    client: httpx.AsyncClient, asaas: respx.MockRouter
) -> None:
    mock_asaas_success(asaas)
    order = await create_order(client)
    await post_payment(client, order["id"], "PIX", key="chave-1")

    response = await post_payment(client, order["id"], "BOLETO", key="chave-1")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"


async def test_order_with_active_payment_returns_409(
    client: httpx.AsyncClient, asaas: respx.MockRouter
) -> None:
    mock_asaas_success(asaas)
    order = await create_order(client)
    await post_payment(client, order["id"])

    response = await post_payment(client, order["id"])

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ORDER_ALREADY_HAS_ACTIVE_PAYMENT"


async def test_unknown_order_returns_404(client: httpx.AsyncClient) -> None:
    response = await post_payment(client, str(uuid.uuid4()))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ORDER_NOT_FOUND"


async def test_gateway_timeout_returns_504_and_retry_does_not_duplicate_charge(
    client: httpx.AsyncClient,
    asaas: respx.MockRouter,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    routes = mock_asaas_success(asaas)
    routes["charge"].mock(side_effect=httpx.ReadTimeout("timeout"))
    order = await create_order(client)

    first = await post_payment(client, order["id"], key="chave-1")

    assert first.status_code == 504
    assert first.json()["error"]["code"] == "GATEWAY_TIMEOUT"
    payment = await only_payment(session_factory)
    assert payment.status == PaymentStatus.PENDING
    assert payment.gateway_payment_id is None

    # A cobrança foi criada no Asaas apesar do timeout; o retry deve encontrá-la.
    lookup = asaas.get("/payments").respond(
        200, json={"data": [{"id": "pay_1", "status": "PENDING"}]}
    )
    second = await post_payment(client, order["id"], key="chave-1")

    assert second.status_code == 200, second.text
    assert second.json()["gateway_payment_id"] == "pay_1"
    assert second.json()["pix"] is not None
    assert lookup.calls.last.request.url.params["externalReference"] == str(payment.id)
    assert routes["charge"].call_count == 1


async def test_retry_after_timeout_creates_charge_when_gateway_has_none(
    client: httpx.AsyncClient, asaas: respx.MockRouter
) -> None:
    routes = mock_asaas_success(asaas)
    routes["charge"].mock(side_effect=httpx.ReadTimeout("timeout"))
    order = await create_order(client)
    await post_payment(client, order["id"], key="chave-1")

    asaas.get("/payments").respond(200, json={"data": []})
    routes["charge"].mock(
        return_value=httpx.Response(200, json={"id": "pay_1", "status": "PENDING"})
    )
    response = await post_payment(client, order["id"], key="chave-1")

    assert response.status_code == 200
    assert response.json()["gateway_payment_id"] == "pay_1"


async def test_gateway_unavailable_returns_502(
    client: httpx.AsyncClient, asaas: respx.MockRouter
) -> None:
    routes = mock_asaas_success(asaas)
    routes["customer"].respond(503)
    order = await create_order(client)

    response = await post_payment(client, order["id"])

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "GATEWAY_ERROR"


async def test_gateway_rejection_returns_422_and_marks_payment_failed(
    client: httpx.AsyncClient,
    asaas: respx.MockRouter,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    routes = mock_asaas_success(asaas)
    routes["charge"].respond(
        400, json={"errors": [{"code": "invalid_value", "description": "Valor inválido."}]}
    )
    order = await create_order(client)

    response = await post_payment(client, order["id"])

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "GATEWAY_REJECTED"
    assert response.json()["error"]["details"][0]["code"] == "invalid_value"
    payment = await only_payment(session_factory)
    assert payment.status == PaymentStatus.FAILED
    assert payment.failure_reason == "Valor inválido."

    # FAILED não bloqueia o pedido: dá para tentar de novo com outra chave.
    routes["charge"].respond(200, json={"id": "pay_2", "status": "PENDING"})
    asaas.get("/payments/pay_2/pixQrCode").respond(200, json=QR_CODE)
    retry = await post_payment(client, order["id"])
    assert retry.status_code == 201


async def test_qr_code_failure_returns_502_and_retry_fetches_only_qr_code(
    client: httpx.AsyncClient, asaas: respx.MockRouter
) -> None:
    routes = mock_asaas_success(asaas)
    routes["qr_code"].respond(
        400, json={"errors": [{"code": "x", "description": "Sem chave Pix cadastrada."}]}
    )
    order = await create_order(client)

    first = await post_payment(client, order["id"], key="chave-1")

    assert first.status_code == 502

    routes["qr_code"].respond(200, json=QR_CODE)
    second = await post_payment(client, order["id"], key="chave-1")

    assert second.status_code == 200
    assert second.json()["pix"]["copy_paste"] == QR_CODE["payload"]
    assert routes["charge"].call_count == 1


async def test_get_payment(client: httpx.AsyncClient, asaas: respx.MockRouter) -> None:
    mock_asaas_success(asaas)
    order = await create_order(client)
    created = (await post_payment(client, order["id"])).json()

    response = await client.get(f"/payments/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


async def test_order_lists_its_payments(client: httpx.AsyncClient, asaas: respx.MockRouter) -> None:
    mock_asaas_success(asaas)
    order = await create_order(client)
    created = (await post_payment(client, order["id"])).json()

    response = await client.get(f"/orders/{order['id']}")

    assert [payment["id"] for payment in response.json()["payments"]] == [created["id"]]


async def test_unknown_payment_returns_404(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/payments/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PAYMENT_NOT_FOUND"


async def test_cancel_pending_payment(client: httpx.AsyncClient, asaas: respx.MockRouter) -> None:
    mock_asaas_success(asaas)
    delete = asaas.delete("/payments/pay_1").respond(200, json={"id": "pay_1", "deleted": True})
    order = await create_order(client)
    created = (await post_payment(client, order["id"])).json()

    first = await client.post(f"/payments/{created['id']}/cancel")
    second = await client.post(f"/payments/{created['id']}/cancel")

    assert first.status_code == 200
    assert first.json()["status"] == "CANCELED"
    assert second.status_code == 200
    assert delete.call_count == 1


async def test_cancel_paid_payment_returns_409(
    client: httpx.AsyncClient,
    asaas: respx.MockRouter,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    mock_asaas_success(asaas)
    order = await create_order(client)
    created = (await post_payment(client, order["id"])).json()
    async with session_factory() as session:
        await session.execute(update(Payment).values(status=PaymentStatus.PAID))
        await session.commit()

    response = await client.post(f"/payments/{created['id']}/cancel")

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "INVALID_STATUS_TRANSITION"
    assert error["details"] == {"current_status": "PAID", "target_status": "CANCELED"}


async def test_cancel_with_gateway_down_keeps_payment_pending(
    client: httpx.AsyncClient,
    asaas: respx.MockRouter,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    mock_asaas_success(asaas)
    asaas.delete("/payments/pay_1").respond(500)
    order = await create_order(client)
    created = (await post_payment(client, order["id"])).json()

    response = await client.post(f"/payments/{created['id']}/cancel")

    assert response.status_code == 502
    payment = await load_payment(session_factory, created["id"])
    assert payment.status == PaymentStatus.PENDING


async def test_payment_locked_by_other_request_returns_409(
    client: httpx.AsyncClient,
    asaas: respx.MockRouter,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    mock_asaas_success(asaas)
    order = await create_order(client)
    created = (await post_payment(client, order["id"])).json()

    # Simula outra requisição segurando o lock do pagamento.
    async with session_factory() as other_request:
        await other_request.execute(
            select(Payment).where(Payment.id == uuid.UUID(created["id"])).with_for_update()
        )
        response = await client.post(f"/payments/{created['id']}/cancel")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PAYMENT_IN_PROGRESS"


async def test_concurrent_requests_with_same_key_create_one_charge(
    client: httpx.AsyncClient,
    asaas: respx.MockRouter,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    routes = mock_asaas_success(asaas)
    # Se uma requisição repetida travar o pagamento antes da original, ela o trata como
    # retomada e procura a cobrança no Asaas antes de criar.
    asaas.get("/payments").respond(200, json={"data": []})
    order = await create_order(client)

    responses = await asyncio.gather(
        *(post_payment(client, order["id"], key="chave-1") for _ in range(5))
    )

    # A ordem de execução varia entre máquinas; o que não pode variar é existir uma única
    # cobrança e um único pagamento. Quem não fez o trabalho recebe 200 ou 409.
    statuses = [response.status_code for response in responses]
    assert set(statuses) <= {200, 201, 409}, statuses
    assert any(status in (200, 201) for status in statuses)
    assert routes["charge"].call_count == 1
    async with session_factory() as session:
        payment = (await session.scalars(select(Payment))).one()
    assert payment.gateway_payment_id == "pay_1"


async def test_replay_of_failed_payment_does_not_call_gateway_again(
    client: httpx.AsyncClient, asaas: respx.MockRouter
) -> None:
    routes = mock_asaas_success(asaas)
    routes["charge"].respond(400, json={"errors": [{"code": "x", "description": "Recusado."}]})
    order = await create_order(client)
    await post_payment(client, order["id"], key="chave-1")

    response = await post_payment(client, order["id"], key="chave-1")

    assert response.status_code == 200
    assert response.json()["status"] == "FAILED"
    assert routes["charge"].call_count == 1


async def test_cancel_unknown_payment_returns_404(client: httpx.AsyncClient) -> None:
    response = await client.post(f"/payments/{uuid.uuid4()}/cancel")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PAYMENT_NOT_FOUND"


async def test_cancel_after_timeout_without_charge_only_cancels_locally(
    client: httpx.AsyncClient, asaas: respx.MockRouter
) -> None:
    routes = mock_asaas_success(asaas)
    routes["charge"].mock(side_effect=httpx.ReadTimeout("timeout"))
    order = await create_order(client)
    await post_payment(client, order["id"])
    asaas.get("/payments").respond(200, json={"data": []})
    delete = asaas.delete(url__regex=r"/payments/.+").respond(200, json={"deleted": True})

    payments = (await client.get(f"/orders/{order['id']}")).json()["payments"]
    response = await client.post(f"/payments/{payments[0]['id']}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "CANCELED"
    assert not delete.called


async def test_cancel_after_timeout_finds_and_cancels_charge(
    client: httpx.AsyncClient, asaas: respx.MockRouter
) -> None:
    routes = mock_asaas_success(asaas)
    routes["charge"].mock(side_effect=httpx.ReadTimeout("timeout"))
    order = await create_order(client)
    await post_payment(client, order["id"])
    asaas.get("/payments").respond(200, json={"data": [{"id": "pay_1", "status": "PENDING"}]})
    delete = asaas.delete("/payments/pay_1").respond(200, json={"id": "pay_1", "deleted": True})

    payments = (await client.get(f"/orders/{order['id']}")).json()["payments"]
    response = await client.post(f"/payments/{payments[0]['id']}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "CANCELED"
    assert delete.called
