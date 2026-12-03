import json
import logging
from collections.abc import AsyncIterator
from datetime import date
from decimal import Decimal

import httpx
import pytest
import respx

from app.config import Settings
from app.domain.payment_method import PaymentMethod
from app.domain.payment_status import PaymentStatus
from app.gateways.asaas.client import AsaasGateway, build_asaas_http_client
from app.gateways.base import (
    ChargeRequest,
    CustomerData,
    GatewayError,
    GatewayRejectedError,
    GatewayTimeoutError,
)

BASE_URL = "https://asaas.test/v3"
FAKE_API_KEY = "$aact_hmlg_chave_falsa_para_teste"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://unused",
        api_key="a" * 16,
        asaas_base_url=BASE_URL,
        asaas_api_key=FAKE_API_KEY,
        asaas_webhook_token="t" * 32,
        asaas_timeout_seconds=2,
    )


@pytest.fixture
async def gateway(settings: Settings) -> AsyncIterator[AsaasGateway]:
    async with build_asaas_http_client(settings) as http_client:
        yield AsaasGateway(http_client)


@pytest.fixture
def asaas() -> respx.MockRouter:
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as router:
        yield router


def charge_request(method: PaymentMethod = PaymentMethod.PIX, cents: int = 10090) -> ChargeRequest:
    return ChargeRequest(
        gateway_customer_id="cus_123",
        method=method,
        amount_cents=cents,
        due_date=date(2026, 12, 10),
        description="Ebook Python",
        external_reference="ref-1",
    )


def sent_body(route: respx.Route) -> dict:
    return json.loads(route.calls.last.request.content)


async def test_create_customer_sends_headers_and_body(
    gateway: AsaasGateway, asaas: respx.MockRouter
) -> None:
    route = asaas.post("/customers").respond(200, json={"id": "cus_123", "name": "Ana"})

    customer_id = await gateway.create_customer(
        CustomerData(
            name="Ana", email="ana@example.com", cpf="12345678909", external_reference="c1"
        )
    )

    assert customer_id == "cus_123"
    request = route.calls.last.request
    assert request.headers["access_token"] == FAKE_API_KEY
    assert request.headers["user-agent"] == "integracao-pagamento"
    assert sent_body(route) == {
        "name": "Ana",
        "email": "ana@example.com",
        "cpfCnpj": "12345678909",
        "externalReference": "c1",
        "notificationDisabled": True,
    }


@pytest.mark.parametrize(
    ("method", "billing_type"), [(PaymentMethod.PIX, "PIX"), (PaymentMethod.BOLETO, "BOLETO")]
)
async def test_create_charge_maps_request_and_response(
    gateway: AsaasGateway, asaas: respx.MockRouter, method: PaymentMethod, billing_type: str
) -> None:
    route = asaas.post("/payments").respond(
        200,
        json={"id": "pay_1", "status": "PENDING", "invoiceUrl": "https://asaas.test/i/pay_1"},
    )

    charge = await gateway.create_charge(charge_request(method))

    assert charge.id == "pay_1"
    assert charge.status == PaymentStatus.PENDING
    assert charge.invoice_url == "https://asaas.test/i/pay_1"
    assert sent_body(route) == {
        "customer": "cus_123",
        "billingType": billing_type,
        "value": 100.9,
        "dueDate": "2026-12-10",
        "description": "Ebook Python",
        "externalReference": "ref-1",
    }


@pytest.mark.parametrize("cents", [1, 10, 99, 100, 10090, 123456, 999999999])
async def test_amount_is_sent_without_rounding_errors(
    gateway: AsaasGateway, asaas: respx.MockRouter, cents: int
) -> None:
    route = asaas.post("/payments").respond(200, json={"id": "pay_1", "status": "PENDING"})

    await gateway.create_charge(charge_request(cents=cents))

    raw_value = json.loads(route.calls.last.request.content, parse_float=Decimal)["value"]
    assert raw_value * 100 == cents


async def test_rejected_request_raises_with_asaas_details(
    gateway: AsaasGateway, asaas: respx.MockRouter
) -> None:
    asaas.post("/payments").respond(
        400,
        json={"errors": [{"code": "invalid_value", "description": "Valor inválido."}]},
    )

    with pytest.raises(GatewayRejectedError) as exc_info:
        await gateway.create_charge(charge_request())

    assert exc_info.value.details == [{"code": "invalid_value", "description": "Valor inválido."}]


@pytest.mark.parametrize("status_code", [401, 403, 404, 500, 503])
async def test_other_error_status_raises_gateway_error(
    gateway: AsaasGateway, asaas: respx.MockRouter, status_code: int
) -> None:
    asaas.post("/payments").respond(status_code, json={"errors": []})

    with pytest.raises(GatewayError) as exc_info:
        await gateway.create_charge(charge_request())

    assert not isinstance(exc_info.value, GatewayRejectedError | GatewayTimeoutError)


@pytest.mark.parametrize("timeout_error", [httpx.ReadTimeout, httpx.ConnectTimeout])
async def test_timeout_raises_gateway_timeout(
    gateway: AsaasGateway, asaas: respx.MockRouter, timeout_error: type[httpx.TimeoutException]
) -> None:
    asaas.post("/payments").mock(side_effect=timeout_error("timeout"))

    with pytest.raises(GatewayTimeoutError):
        await gateway.create_charge(charge_request())


async def test_connection_error_raises_gateway_error(
    gateway: AsaasGateway, asaas: respx.MockRouter
) -> None:
    asaas.post("/payments").mock(side_effect=httpx.ConnectError("connection refused"))

    with pytest.raises(GatewayError):
        await gateway.create_charge(charge_request())


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>erro</html>"),
        httpx.Response(200, json={"status": "PENDING"}),
        httpx.Response(200, json=["inesperado"]),
    ],
)
async def test_unexpected_response_raises_gateway_error(
    gateway: AsaasGateway, asaas: respx.MockRouter, response: httpx.Response
) -> None:
    asaas.post("/payments").mock(return_value=response)

    with pytest.raises(GatewayError):
        await gateway.create_charge(charge_request())


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(400, text="Bad Request"),
        httpx.Response(400, json=["inesperado"]),
        httpx.Response(400, json={"errors": "texto"}),
        httpx.Response(400, json={"errors": ["texto"]}),
    ],
    ids=["sem-json", "lista", "errors-texto", "item-texto"],
)
async def test_rejection_with_unexpected_error_body_has_empty_details(
    gateway: AsaasGateway, asaas: respx.MockRouter, response: httpx.Response
) -> None:
    asaas.post("/payments").mock(return_value=response)

    with pytest.raises(GatewayRejectedError) as exc_info:
        await gateway.create_charge(charge_request())

    assert exc_info.value.details == []


async def test_find_charge_by_reference(gateway: AsaasGateway, asaas: respx.MockRouter) -> None:
    route = asaas.get("/payments").respond(
        200, json={"data": [{"id": "pay_1", "status": "RECEIVED"}]}
    )

    charge = await gateway.find_charge_by_reference("ref-1")

    assert route.calls.last.request.url.params["externalReference"] == "ref-1"
    assert charge is not None
    assert charge.status == PaymentStatus.PAID


async def test_find_charge_by_reference_returns_none_when_missing(
    gateway: AsaasGateway, asaas: respx.MockRouter
) -> None:
    asaas.get("/payments").respond(200, json={"data": []})

    assert await gateway.find_charge_by_reference("ref-1") is None


async def test_get_pix_qr_code(gateway: AsaasGateway, asaas: respx.MockRouter) -> None:
    asaas.get("/payments/pay_1/pixQrCode").respond(
        200,
        json={
            "encodedImage": "iVBORw0KGgo=",
            "payload": "00020101021226730014br.gov.bcb.pix",
            "expirationDate": "2026-12-10 23:59:59",
        },
    )

    qr_code = await gateway.get_pix_qr_code("pay_1")

    assert qr_code.copy_paste == "00020101021226730014br.gov.bcb.pix"
    assert qr_code.image_base64 == "iVBORw0KGgo="
    assert qr_code.expires_at.isoformat() == "2026-12-10T23:59:59-03:00"


async def test_get_pix_qr_code_with_invalid_date_raises(
    gateway: AsaasGateway, asaas: respx.MockRouter
) -> None:
    asaas.get("/payments/pay_1/pixQrCode").respond(
        200, json={"encodedImage": "x", "payload": "y", "expirationDate": "amanhã"}
    )

    with pytest.raises(GatewayError):
        await gateway.get_pix_qr_code("pay_1")


async def test_cancel_charge(gateway: AsaasGateway, asaas: respx.MockRouter) -> None:
    route = asaas.delete("/payments/pay_1").respond(200, json={"id": "pay_1", "deleted": True})

    await gateway.cancel_charge("pay_1")

    assert route.called


async def test_cancel_charge_not_confirmed_raises(
    gateway: AsaasGateway, asaas: respx.MockRouter
) -> None:
    asaas.delete("/payments/pay_1").respond(200, json={"id": "pay_1", "deleted": False})

    with pytest.raises(GatewayError):
        await gateway.cancel_charge("pay_1")


async def test_api_key_and_personal_data_never_logged(
    gateway: AsaasGateway, asaas: respx.MockRouter, caplog: pytest.LogCaptureFixture
) -> None:
    asaas.post("/customers").respond(400, json={"errors": [{"code": "x", "description": "y"}]})
    caplog.set_level(logging.DEBUG)

    with pytest.raises(GatewayRejectedError) as exc_info:
        await gateway.create_customer(
            CustomerData(
                name="Ana", email="ana@example.com", cpf="12345678909", external_reference="c1"
            )
        )

    # Garante que houve log; sem isso a checagem abaixo passaria mesmo com logs desligados.
    assert any(record.name == "app.gateways.asaas.client" for record in caplog.records)
    logged = " ".join(f"{record.getMessage()} {record.__dict__}" for record in caplog.records)
    for sensitive in (FAKE_API_KEY, "12345678909", "ana@example.com"):
        assert sensitive not in logged
        assert sensitive not in str(exc_info.value)
