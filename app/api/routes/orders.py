import uuid

from fastapi import APIRouter, status

from app.api.dependencies import SessionDep
from app.schemas.order import OrderCreate, OrderResponse
from app.services import order_service

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_order(data: OrderCreate, session: SessionDep) -> OrderResponse:
    order = await order_service.create_order(session, data)
    return OrderResponse.from_model(order)


@router.get("/{order_id}")
async def get_order(order_id: uuid.UUID, session: SessionDep) -> OrderResponse:
    order = await order_service.get_order(session, order_id)
    return OrderResponse.from_model(order)
