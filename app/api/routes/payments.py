import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response, status

from app.api.dependencies import GatewayDep, SessionDep, SettingsDep
from app.api.docs import GATEWAY_ERRORS, VALIDATION_EXAMPLE, error_doc, not_found
from app.schemas.pagination import Page
from app.schemas.payment import PaymentCreate, PaymentFilters, PaymentResponse
from app.services import payment_service

router = APIRouter(prefix="/payments", tags=["payments"])

IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=100,
        description="Valor único por tentativa de pagamento (ex.: um UUID). "
        "Repita o mesmo valor ao reenviar a mesma requisição.",
        examples=["b7e3c1d2-4f5a-4b6c-8d7e-9f0a1b2c3d4e"],
    ),
]

PAYMENT_NOT_FOUND = not_found("PAYMENT", "Pagamento não encontrado.")
PAYMENT_IN_PROGRESS = (
    "PAYMENT_IN_PROGRESS",
    "Outra requisição está processando este pagamento. Tente novamente.",
    None,
)
UUID_VALIDATION_ERROR = {
    422: error_doc(
        "UUID inválido no path.",
        (
            "VALIDATION_ERROR",
            "Dados de entrada inválidos.",
            [
                {
                    "field": "payment_id",
                    "message": "Input should be a valid UUID",
                    "type": "uuid_parsing",
                }
            ],
        ),
    )
}

CREATE_DESCRIPTION = """
Cria a cobrança no Asaas e devolve o pagamento. Para PIX, a resposta já traz o QR Code e o
código copia e cola em `pix`. Para boleto, use `invoice_url`.

**Idempotência:** o header `Idempotency-Key` é obrigatório.

- Mesma chave e mesmo corpo: devolve o pagamento existente com **200** e o header
  `Idempotent-Replayed: true`. Nenhuma cobrança nova é criada.
- Se a tentativa anterior parou no meio (ex.: **504**), a repetição continua de onde parou e
  procura a cobrança no Asaas antes de criar outra.
- Mesma chave com outro corpo: **422** `IDEMPOTENCY_KEY_REUSED`.

O status muda para PAID, EXPIRED etc. quando o Asaas avisa pelo webhook.
"""


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Criar pagamento",
    description=CREATE_DESCRIPTION,
    responses={
        200: {
            "model": PaymentResponse,
            "description": "Repetição de uma requisição já feita com a mesma Idempotency-Key.",
            "headers": {
                "Idempotent-Replayed": {
                    "description": "Sempre `true` nesta resposta.",
                    "schema": {"type": "string"},
                }
            },
        },
        400: error_doc(
            "Header Idempotency-Key ausente ou inválido, ou JSON malformado.",
            (
                "INVALID_HEADER",
                "Header ausente ou inválido: Idempotency-Key.",
                [{"field": "Idempotency-Key", "message": "Field required", "type": "missing"}],
            ),
            ("MALFORMED_JSON", "O corpo da requisição não é um JSON válido.", None),
        ),
        **not_found("ORDER", "Pedido não encontrado."),
        409: error_doc(
            "O pedido já tem um pagamento ativo, ou o pagamento está sendo processado.",
            (
                "ORDER_ALREADY_HAS_ACTIVE_PAYMENT",
                "O pedido já tem um pagamento pendente, pago ou vencido.",
                None,
            ),
            PAYMENT_IN_PROGRESS,
        ),
        422: error_doc(
            "Dados inválidos, Idempotency-Key reutilizada ou cobrança recusada pelo Asaas.",
            VALIDATION_EXAMPLE,
            (
                "IDEMPOTENCY_KEY_REUSED",
                "Esta Idempotency-Key já foi usada com outro conteúdo.",
                None,
            ),
            (
                "GATEWAY_REJECTED",
                "O Asaas recusou os dados enviados.",
                [
                    {
                        "code": "invalid_object",
                        "description": "O valor da cobrança (R$ 1,00) menos o valor do desconto "
                        "(R$ 0,00) não pode ser menor que R$ 5,00.",
                    }
                ],
            ),
        ),
        **GATEWAY_ERRORS,
    },
)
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


@router.get(
    "",
    summary="Listar pagamentos",
    description=(
        "Lista paginada, do pagamento mais novo ao mais antigo. Filtros opcionais por status "
        "e por período de criação. Exemplo: `?status=PAID&status=PENDING"
        "&created_from=2026-12-01T00:00:00-03:00&page=1&page_size=20`."
    ),
    responses={
        422: error_doc(
            "Filtro ou paginação inválidos.",
            (
                "VALIDATION_ERROR",
                "Dados de entrada inválidos.",
                [
                    {
                        "field": "",
                        "message": "created_from deve ser anterior a created_to.",
                        "type": "value_error",
                    }
                ],
            ),
        )
    },
)
async def list_payments(
    filters: Annotated[PaymentFilters, Query()], session: SessionDep
) -> Page[PaymentResponse]:
    result = await payment_service.list_payments(session, filters)
    return Page[PaymentResponse](
        items=[PaymentResponse.from_model(payment) for payment in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
        total_pages=result.total_pages,
    )


@router.get(
    "/{payment_id}",
    summary="Consultar pagamento",
    responses={**PAYMENT_NOT_FOUND, **UUID_VALIDATION_ERROR},
)
async def get_payment(payment_id: uuid.UUID, session: SessionDep) -> PaymentResponse:
    payment = await payment_service.get_payment(session, payment_id)
    return PaymentResponse.from_model(payment)


@router.post(
    "/{payment_id}/cancel",
    summary="Cancelar pagamento",
    description=(
        "Remove a cobrança no Asaas e muda o status para CANCELED. Só é permitido a partir de "
        "PENDING ou EXPIRED. Cancelar um pagamento já cancelado devolve **200** sem efeito."
    ),
    responses={
        **PAYMENT_NOT_FOUND,
        409: error_doc(
            "Transição de status não permitida, ou o pagamento está sendo processado.",
            (
                "INVALID_STATUS_TRANSITION",
                "Não é possível mudar o pagamento de PAID para CANCELED.",
                {"current_status": "PAID", "target_status": "CANCELED"},
            ),
            PAYMENT_IN_PROGRESS,
        ),
        **UUID_VALIDATION_ERROR,
        **GATEWAY_ERRORS,
    },
)
async def cancel_payment(
    payment_id: uuid.UUID, session: SessionDep, gateway: GatewayDep
) -> PaymentResponse:
    payment = await payment_service.cancel_payment(session, gateway, payment_id)
    return PaymentResponse.from_model(payment)
