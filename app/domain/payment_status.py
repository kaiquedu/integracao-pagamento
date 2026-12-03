from enum import StrEnum

from app.domain.errors import InvalidStatusTransitionError


class PaymentStatus(StrEnum):
    PENDING = "PENDING"
    PAID = "PAID"
    FAILED = "FAILED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"
    REFUNDED = "REFUNDED"


# Estados ausentes como chave (FAILED, CANCELED, REFUNDED) são finais.
# EXPIRED ainda aceita PAID porque boleto e PIX podem ser pagos depois do vencimento.
ALLOWED_TRANSITIONS: dict[PaymentStatus, frozenset[PaymentStatus]] = {
    PaymentStatus.PENDING: frozenset(
        {
            PaymentStatus.PAID,
            PaymentStatus.FAILED,
            PaymentStatus.CANCELED,
            PaymentStatus.EXPIRED,
        }
    ),
    PaymentStatus.EXPIRED: frozenset({PaymentStatus.PAID, PaymentStatus.CANCELED}),
    PaymentStatus.PAID: frozenset({PaymentStatus.REFUNDED}),
}


def check_transition(current: PaymentStatus, target: PaymentStatus) -> bool:
    """Retorna True se o status deve mudar e False se ele já é o alvo.

    Levanta InvalidStatusTransitionError quando a transição não é permitida.
    """
    if current == target:
        return False
    if target not in ALLOWED_TRANSITIONS.get(current, frozenset()):
        raise InvalidStatusTransitionError(current, target)
    return True
