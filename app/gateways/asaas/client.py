import json
import logging
import time
from decimal import Decimal
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.gateways.asaas.mapper import (
    BILLING_TYPES,
    cents_to_reais,
    map_charge_status,
    parse_asaas_datetime,
)
from app.gateways.asaas.schemas import (
    AsaasCharge,
    AsaasChargeList,
    AsaasCustomer,
    AsaasDeletedCharge,
    AsaasPixQrCode,
)
from app.gateways.base import (
    ChargeRequest,
    CustomerData,
    GatewayCharge,
    GatewayError,
    GatewayRejectedError,
    GatewayTimeoutError,
    PixQrCode,
)

logger = logging.getLogger(__name__)


def build_asaas_http_client(settings: Settings) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=settings.asaas_base_url,
        headers={
            "access_token": settings.asaas_api_key.get_secret_value(),
            "User-Agent": settings.asaas_user_agent,
            "Content-Type": "application/json",
        },
        timeout=settings.asaas_timeout_seconds,
    )


def _encode_json(value: Any) -> Any:
    # JSON só tem um tipo numérico. O valor fica em Decimal até aqui e só vira número na
    # serialização; o repr curto do float garante que 10090 centavos saia como 100.9.
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"Tipo não serializável: {type(value).__name__}")


def _parse[T: BaseModel](model: type[T], data: Any) -> T:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise GatewayError("Resposta inesperada do Asaas.") from exc


def _to_gateway_charge(charge: AsaasCharge) -> GatewayCharge:
    return GatewayCharge(
        id=charge.id,
        status=map_charge_status(charge.status, charge.deleted),
        invoice_url=charge.invoice_url,
    )


class AsaasGateway:
    name = "asaas"

    def __init__(self, http_client: httpx.AsyncClient) -> None:
        self._http = http_client

    async def create_customer(self, data: CustomerData) -> str:
        body = {
            "name": data.name,
            "email": data.email,
            "cpfCnpj": data.cpf,
            "externalReference": data.external_reference,
            # Evita que o Asaas envie e-mails e SMS de cobrança durante os testes.
            "notificationDisabled": True,
        }
        response = await self._request("POST", "/customers", body=body)
        return _parse(AsaasCustomer, response).id

    async def create_charge(self, request: ChargeRequest) -> GatewayCharge:
        body = {
            "customer": request.gateway_customer_id,
            "billingType": BILLING_TYPES[request.method],
            "value": cents_to_reais(request.amount_cents),
            "dueDate": request.due_date.isoformat(),
            "description": request.description,
            "externalReference": request.external_reference,
        }
        response = await self._request("POST", "/payments", body=body)
        return _to_gateway_charge(_parse(AsaasCharge, response))

    async def find_charge_by_reference(self, external_reference: str) -> GatewayCharge | None:
        response = await self._request(
            "GET", "/payments", params={"externalReference": external_reference}
        )
        charges = _parse(AsaasChargeList, response).data
        return _to_gateway_charge(charges[0]) if charges else None

    async def get_pix_qr_code(self, charge_id: str) -> PixQrCode:
        response = await self._request("GET", f"/payments/{charge_id}/pixQrCode")
        qr_code = _parse(AsaasPixQrCode, response)
        try:
            expires_at = parse_asaas_datetime(qr_code.expiration_date)
        except ValueError as exc:
            raise GatewayError("Resposta inesperada do Asaas.") from exc
        return PixQrCode(
            copy_paste=qr_code.payload,
            image_base64=qr_code.encoded_image,
            expires_at=expires_at,
        )

    async def cancel_charge(self, charge_id: str) -> None:
        response = await self._request("DELETE", f"/payments/{charge_id}")
        if not _parse(AsaasDeletedCharge, response).deleted:
            raise GatewayError("O Asaas não confirmou o cancelamento da cobrança.")

    async def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
    ) -> Any:
        content = json.dumps(body, default=_encode_json) if body is not None else None
        started = time.perf_counter()
        try:
            response = await self._http.request(method, path, content=content, params=params)
        except httpx.TimeoutException as exc:
            logger.warning("asaas timeout", extra={"method": method, "path": path})
            raise GatewayTimeoutError("O Asaas não respondeu dentro do tempo limite.") from exc
        except httpx.HTTPError as exc:
            logger.warning("asaas indisponivel", extra={"method": method, "path": path})
            raise GatewayError("Não foi possível se comunicar com o Asaas.") from exc

        # Só metadados no log: o corpo pode ter CPF e e-mail, e os headers têm a chave de API.
        logger.info(
            "asaas response",
            extra={
                "method": method,
                "path": path,
                "status_code": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000),
            },
        )

        if response.status_code == 400:
            raise GatewayRejectedError(
                "O Asaas recusou os dados enviados.", details=_error_details(response)
            )
        if response.status_code >= 400:
            raise GatewayError(f"O Asaas respondeu com status {response.status_code}.")

        try:
            return response.json()
        except ValueError as exc:
            raise GatewayError("Resposta inesperada do Asaas.") from exc


def _error_details(response: httpx.Response) -> list[dict[str, Any]]:
    try:
        errors = response.json().get("errors", [])
    except (ValueError, AttributeError):
        return []
    if not isinstance(errors, list):
        return []
    return [
        {"code": item.get("code"), "description": item.get("description")}
        for item in errors
        if isinstance(item, dict)
    ]
