from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin


class Customer(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "customers"

    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    cpf: Mapped[str] = mapped_column(String(11), unique=True)
    gateway_customer_id: Mapped[str | None] = mapped_column(String(64), unique=True)
