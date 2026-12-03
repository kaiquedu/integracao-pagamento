import uuid

from fastapi import APIRouter, status

from app.api.dependencies import SessionDep
from app.api.docs import MALFORMED_JSON, VALIDATION_ERROR, error_doc, not_found
from app.schemas.order import OrderCreate, OrderResponse
from app.services import order_service

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Criar pedido",
    description=(
        "Cria um pedido de um produto. O preço é copiado do produto neste momento. "
        "Se já existir um cliente com o mesmo CPF, ele é reaproveitado."
    ),
    responses={
        **MALFORMED_JSON,
        **not_found("PRODUCT", "Produto não encontrado."),
        409: error_doc(
            "Produto inativo.",
            ("PRODUCT_INACTIVE", "O produto não está disponível para venda.", None),
        ),
        **VALIDATION_ERROR,
    },
)
async def create_order(data: OrderCreate, session: SessionDep) -> OrderResponse:
    order = await order_service.create_order(session, data)
    return OrderResponse.from_model(order)


@router.get(
    "/{order_id}",
    summary="Consultar pedido",
    description="Retorna o pedido com todos os pagamentos dele, do mais antigo ao mais novo.",
    responses={**not_found("ORDER", "Pedido não encontrado."), **VALIDATION_ERROR},
)
async def get_order(order_id: uuid.UUID, session: SessionDep) -> OrderResponse:
    order = await order_service.get_order(session, order_id)
    return OrderResponse.from_model(order)
