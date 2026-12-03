import pytest

from app.domain.payment_status import PaymentStatus
from app.gateways.asaas.mapper import map_webhook_event


@pytest.mark.parametrize(
    ("event_type", "expected"),
    [
        ("PAYMENT_CONFIRMED", PaymentStatus.PAID),
        ("PAYMENT_RECEIVED", PaymentStatus.PAID),
        ("PAYMENT_OVERDUE", PaymentStatus.EXPIRED),
        ("PAYMENT_DELETED", PaymentStatus.CANCELED),
        ("PAYMENT_REFUNDED", PaymentStatus.REFUNDED),
        ("PAYMENT_CREATED", None),
        ("PAYMENT_UPDATED", None),
        ("PAYMENT_RESTORED", None),
        ("PAYMENT_CHARGEBACK_REQUESTED", None),
    ],
)
def test_map_webhook_event(event_type: str, expected: PaymentStatus | None) -> None:
    assert map_webhook_event(event_type) == expected
