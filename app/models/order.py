import uuid
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin

if TYPE_CHECKING:
    from app.models.customer import Customer
    from app.models.payment import Payment


class Order(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (CheckConstraint("amount_cents > 0", name="amount_cents_positive"),)

    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"))
    # Cópia do preço no momento do pedido, para não mudar se o produto for alterado.
    amount_cents: Mapped[int]

    # lazy="raise" faz um acesso sem carregamento explícito falhar alto, em vez de
    # disparar uma query escondida (que em modo async nem funcionaria).
    customer: Mapped["Customer"] = relationship(lazy="raise")
    payments: Mapped[list["Payment"]] = relationship(lazy="raise", order_by="Payment.created_at")
