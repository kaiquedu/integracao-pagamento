import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Response, status

from app.api.dependencies import GatewayDep, SessionDep, SettingsDep
from app.schemas.payment import PaymentCreate, PaymentResponse
from app.services import payment_service

router = APIRouter(prefix="/payments", tags=["payments"])

IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=100)]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_payment(
    data: PaymentCreate,
    idempotency_key: IdempotencyKey,
    response: Response,
    session: SessionDep,
    gateway: GatewayDep,
    settings: SettingsDep,
) -> PaymentResponse:
    result = await payment_service.create_payment(
        session, gateway, data, idempotency_key, settings.payment_due_days
    )
    if result.replayed:
        response.status_code = status.HTTP_200_OK
        response.headers["Idempotent-Replayed"] = "true"
    return PaymentResponse.from_model(result.payment)


@router.get("/{payment_id}")
async def get_payment(payment_id: uuid.UUID, session: SessionDep) -> PaymentResponse:
    payment = await payment_service.get_payment(session, payment_id)
    return PaymentResponse.from_model(payment)


@router.post("/{payment_id}/cancel")
async def cancel_payment(
    payment_id: uuid.UUID, session: SessionDep, gateway: GatewayDep
) -> PaymentResponse:
    payment = await payment_service.cancel_payment(session, gateway, payment_id)
    return PaymentResponse.from_model(payment)
