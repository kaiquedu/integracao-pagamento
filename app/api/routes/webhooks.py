import hmac
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel

from app.api.dependencies import SessionDep, SettingsDep
from app.api.docs import MALFORMED_JSON, VALIDATION_ERROR, error_doc
from app.domain.errors import InvalidWebhookTokenError
from app.gateways.asaas.schemas import AsaasWebhookEvent
from app.services import webhook_service
from app.services.webhook_service import WebhookOutcome

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


class WebhookAck(BaseModel):
    received: bool = True
    result: WebhookOutcome


def verify_asaas_token(
    settings: SettingsDep,
    token: Annotated[
        str | None,
        Header(
            alias="asaas-access-token",
            description="Auth Token configurado no webhook do painel do Asaas.",
        ),
    ] = None,
) -> None:
    expected = settings.asaas_webhook_token.get_secret_value()
    # compare_digest leva o mesmo tempo acertando ou errando, o que impede descobrir o
    # token medindo o tempo de resposta.
    if token is None or not hmac.compare_digest(token.encode(), expected.encode()):
        logger.warning("webhook com token invalido", extra={"token_present": token is not None})
        raise InvalidWebhookTokenError()


WEBHOOK_DESCRIPTION = """
Recebe os eventos de cobrança do Asaas. Não é chamado pelos clientes da API.

- O header `asaas-access-token` precisa ser igual ao `ASAAS_WEBHOOK_TOKEN`.
- Eventos repetidos (mesmo `id`) são ignorados: `result` = `DUPLICATE`.
- Eventos que não mudam o status, de cobranças desconhecidas ou com transição inválida
  respondem **200** com `result` = `IGNORED`. Responder erro faria o Asaas reenviar o evento
  e, depois de 15 falhas, pausar a fila.
"""


@router.post(
    "/asaas",
    summary="Receber webhook do Asaas",
    description=WEBHOOK_DESCRIPTION,
    dependencies=[Depends(verify_asaas_token)],
    responses={
        **MALFORMED_JSON,
        401: error_doc(
            "Token ausente ou diferente do configurado.",
            ("INVALID_WEBHOOK_TOKEN", "Token do webhook ausente ou inválido.", None),
        ),
        **VALIDATION_ERROR,
    },
)
async def receive_asaas_webhook(event: AsaasWebhookEvent, session: SessionDep) -> WebhookAck:
    result = await webhook_service.process_asaas_event(session, event)
    return WebhookAck(result=result)
