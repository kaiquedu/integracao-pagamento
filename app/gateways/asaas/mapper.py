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


# Eventos fora desta tabela (PAYMENT_CREATED, PAYMENT_UPDATED, chargeback etc.) são
# registrados, mas não mudam o status.
WEBHOOK_EVENT_STATUS_MAP = {
    "PAYMENT_CONFIRMED": PaymentStatus.PAID,
    "PAYMENT_RECEIVED": PaymentStatus.PAID,
    "PAYMENT_OVERDUE": PaymentStatus.EXPIRED,
    "PAYMENT_DELETED": PaymentStatus.CANCELED,
    "PAYMENT_REFUNDED": PaymentStatus.REFUNDED,
}


def map_webhook_event(event_type: str) -> PaymentStatus | None:
    return WEBHOOK_EVENT_STATUS_MAP.get(event_type)


def cents_to_reais(amount_cents: int) -> Decimal:
    return Decimal(amount_cents) / 100


def map_charge_status(asaas_status: str, deleted: bool) -> PaymentStatus | None:
    if deleted:
        return PaymentStatus.CANCELED
    return CHARGE_STATUS_MAP.get(asaas_status)


def parse_asaas_datetime(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=ASAAS_TIMEZONE)
