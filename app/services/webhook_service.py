import logging
from typing import Literal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.errors import InvalidStatusTransitionError
from app.gateways.asaas.mapper import map_webhook_event
from app.gateways.asaas.schemas import AsaasWebhookEvent
from app.models import Payment, WebhookEvent, WebhookEventResult
from app.services.payment_service import apply_status

logger = logging.getLogger(__name__)

WebhookOutcome = Literal["PROCESSED", "IGNORED", "DUPLICATE"]


async def process_asaas_event(session: AsyncSession, event: AsaasWebhookEvent) -> WebhookOutcome:
    gateway_payment_id = event.payment.id if event.payment else None

    # O INSERT com ON CONFLICT é o dedupe: se o event_id já existe, nada é inserido.
    # Duas entregas simultâneas do mesmo evento esperam uma pela outra no índice unique,
    # então só uma delas segue para mudar o status.
    event_row_id = await session.scalar(
        insert(WebhookEvent)
        .values(
            event_id=event.id,
            event_type=event.event,
            gateway_payment_id=gateway_payment_id,
            payload=event.model_dump(mode="json"),
            result=WebhookEventResult.IGNORED,
        )
        .on_conflict_do_nothing(index_elements=["event_id"])
        .returning(WebhookEvent.id)
    )
    if event_row_id is None:
        await session.rollback()
        logger.info("webhook duplicado", extra={"event_id": event.id})
        return "DUPLICATE"

    result = await _apply_event(session, event, gateway_payment_id)
    if result == WebhookEventResult.PROCESSED:
        event_row = await session.get_one(WebhookEvent, event_row_id)
        event_row.result = result
    await session.commit()
    return "PROCESSED" if result == WebhookEventResult.PROCESSED else "IGNORED"


async def _apply_event(
    session: AsyncSession, event: AsaasWebhookEvent, gateway_payment_id: str | None
) -> WebhookEventResult:
    target_status = map_webhook_event(event.event)
    log_extra = {"event_id": event.id, "event_type": event.event}
    if target_status is None or gateway_payment_id is None:
        return WebhookEventResult.IGNORED

    payment = await session.scalar(
        select(Payment).where(Payment.gateway_payment_id == gateway_payment_id).with_for_update()
    )
    if payment is None:
        logger.warning("webhook de cobranca desconhecida", extra=log_extra)
        return WebhookEventResult.IGNORED

    previous_status = payment.status
    try:
        apply_status(payment, target_status)
    except InvalidStatusTransitionError:
        # Respondemos 200 mesmo assim: um erro faria o Asaas reenviar o evento até pausar
        # a fila. Isso também protege contra eventos fora de ordem (ex.: OVERDUE depois de PAID).
        logger.warning(
            "webhook com transicao invalida",
            extra={**log_extra, "current_status": previous_status, "target": target_status},
        )
        return WebhookEventResult.IGNORED

    logger.info(
        "webhook processado",
        extra={**log_extra, "from_status": previous_status, "to_status": payment.status},
    )
    return WebhookEventResult.PROCESSED
