import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domain.errors import NotFoundError, ProductInactiveError
from app.models import Customer, Order
from app.schemas.order import CustomerInput, OrderCreate
from app.services.product_service import get_product


async def create_order(session: AsyncSession, data: OrderCreate) -> Order:
    product = await get_product(session, data.product_id)
    if not product.active:
        raise ProductInactiveError()

    customer = await _get_or_create_customer(session, data.customer)
    order = Order(customer_id=customer.id, product_id=product.id, amount_cents=product.price_cents)
    session.add(order)
    await session.commit()
    return await get_order(session, order.id)


async def get_order(session: AsyncSession, order_id: uuid.UUID) -> Order:
    order = await session.scalar(
        select(Order)
        .where(Order.id == order_id)
        .options(selectinload(Order.customer), selectinload(Order.payments))
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise NotFoundError("ORDER", "Pedido não encontrado.")
    return order


async def _get_or_create_customer(session: AsyncSession, data: CustomerInput) -> Customer:
    # ON CONFLICT evita erro quando dois pedidos com o mesmo CPF chegam ao mesmo tempo.
    # Um cliente já cadastrado é reaproveitado como está.
    await session.execute(
        insert(Customer)
        .values(id=uuid.uuid4(), name=data.name, email=data.email, cpf=data.cpf)
        .on_conflict_do_nothing(index_elements=["cpf"])
    )
    result = await session.scalars(select(Customer).where(Customer.cpf == data.cpf))
    return result.one()
