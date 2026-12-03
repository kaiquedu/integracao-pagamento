from decimal import Decimal

import pytest

from app.domain.payment_status import PaymentStatus
from app.gateways.asaas.mapper import cents_to_reais, map_charge_status


@pytest.mark.parametrize(
    ("asaas_status", "expected"),
    [
        ("PENDING", PaymentStatus.PENDING),
        ("AWAITING_RISK_ANALYSIS", PaymentStatus.PENDING),
        ("CONFIRMED", PaymentStatus.PAID),
        ("RECEIVED", PaymentStatus.PAID),
        ("RECEIVED_IN_CASH", PaymentStatus.PAID),
        ("OVERDUE", PaymentStatus.EXPIRED),
        ("REFUNDED", PaymentStatus.REFUNDED),
        ("CHARGEBACK_REQUESTED", None),
        ("REFUND_IN_PROGRESS", None),
        ("STATUS_NOVO_QUALQUER", None),
    ],
)
def test_map_charge_status(asaas_status: str, expected: PaymentStatus | None) -> None:
    assert map_charge_status(asaas_status, deleted=False) == expected


def test_deleted_charge_is_canceled_regardless_of_status() -> None:
    assert map_charge_status("PENDING", deleted=True) == PaymentStatus.CANCELED


@pytest.mark.parametrize(
    ("cents", "reais"), [(1, "0.01"), (100, "1"), (10090, "100.9"), (999999999, "9999999.99")]
)
def test_cents_to_reais(cents: int, reais: str) -> None:
    assert cents_to_reais(cents) == Decimal(reais)
