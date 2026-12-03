from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.domain.payment_method import PaymentMethod
from app.domain.payment_status import PaymentStatus

# As datas do Asaas vêm sem fuso e estão no horário de Brasília.
ASAAS_TIMEZONE = ZoneInfo("America/Sao_Paulo")

BILLING_TYPES = {
    PaymentMethod.PIX: "PIX",
    PaymentMethod.BOLETO: "BOLETO",
}

CHARGE_STATUS_MAP = {
    "PENDING": PaymentStatus.PENDING,
    "AWAITING_RISK_ANALYSIS": PaymentStatus.PENDING,
    "CONFIRMED": PaymentStatus.PAID,
    "RECEIVED": PaymentStatus.PAID,
    "RECEIVED_IN_CASH": PaymentStatus.PAID,
    "OVERDUE": PaymentStatus.EXPIRED,
    "REFUNDED": PaymentStatus.REFUNDED,
}


def cents_to_reais(amount_cents: int) -> Decimal:
    return Decimal(amount_cents) / 100


def map_charge_status(asaas_status: str, deleted: bool) -> PaymentStatus | None:
    if deleted:
        return PaymentStatus.CANCELED
    return CHARGE_STATUS_MAP.get(asaas_status)


def parse_asaas_datetime(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=ASAAS_TIMEZONE)
