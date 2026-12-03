from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Protocol

from app.domain.payment_method import PaymentMethod
from app.domain.payment_status import PaymentStatus


@dataclass(frozen=True)
class CustomerData:
    name: str
    email: str
    cpf: str
    external_reference: str


@dataclass(frozen=True)
class ChargeRequest:
    gateway_customer_id: str
    method: PaymentMethod
    amount_cents: int
    due_date: date
    description: str
    external_reference: str


@dataclass(frozen=True)
class GatewayCharge:
    id: str
    # None quando o status do gateway não muda nada no nosso modelo (ex.: chargeback).
    status: PaymentStatus | None
    invoice_url: str | None


@dataclass(frozen=True)
class PixQrCode:
    copy_paste: str
    image_base64: str
    expires_at: datetime


class GatewayError(Exception):
    """Falha do gateway que não é culpa do cliente da nossa API (vira 502)."""


class GatewayTimeoutError(GatewayError):
    """O gateway não respondeu a tempo (vira 504). A operação pode ter sido feita ou não."""


class GatewayRejectedError(GatewayError):
    """O gateway recusou os dados enviados (vira 422)."""

    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.details = details or []


class PaymentGateway(Protocol):
    name: str

    async def create_customer(self, data: CustomerData) -> str: ...

    async def create_charge(self, request: ChargeRequest) -> GatewayCharge: ...

    async def find_charge_by_reference(self, external_reference: str) -> GatewayCharge | None: ...

    async def get_pix_qr_code(self, charge_id: str) -> PixQrCode: ...

    async def cancel_charge(self, charge_id: str) -> None: ...
