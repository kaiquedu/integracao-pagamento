import itertools

import pytest

from app.domain.errors import InvalidStatusTransitionError
from app.domain.payment_status import PaymentStatus, check_transition

S = PaymentStatus

VALID_TRANSITIONS = {
    (S.PENDING, S.PAID),
    (S.PENDING, S.FAILED),
    (S.PENDING, S.CANCELED),
    (S.PENDING, S.EXPIRED),
    (S.EXPIRED, S.PAID),
    (S.EXPIRED, S.CANCELED),
    (S.PAID, S.REFUNDED),
}

ALL_CHANGES = [(a, b) for a, b in itertools.product(S, S) if a != b]
INVALID_TRANSITIONS = [pair for pair in ALL_CHANGES if pair not in VALID_TRANSITIONS]


@pytest.mark.parametrize(("current", "target"), sorted(VALID_TRANSITIONS))
def test_valid_transition_returns_true(current: S, target: S) -> None:
    assert check_transition(current, target) is True


@pytest.mark.parametrize(("current", "target"), INVALID_TRANSITIONS)
def test_invalid_transition_raises(current: S, target: S) -> None:
    with pytest.raises(InvalidStatusTransitionError) as exc_info:
        check_transition(current, target)

    assert exc_info.value.code == "INVALID_STATUS_TRANSITION"
    assert exc_info.value.current == current
    assert exc_info.value.target == target


@pytest.mark.parametrize("status", list(S))
def test_same_status_is_a_no_op(status: S) -> None:
    # O Asaas envia PAYMENT_CONFIRMED e PAYMENT_RECEIVED; os dois viram PAID.
    assert check_transition(status, status) is False


@pytest.mark.parametrize("final_status", [S.FAILED, S.CANCELED, S.REFUNDED])
def test_final_status_accepts_no_change(final_status: S) -> None:
    for target in S:
        if target != final_status:
            with pytest.raises(InvalidStatusTransitionError):
                check_transition(final_status, target)
