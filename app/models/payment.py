import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.payment_method import PaymentMethod
from app.domain.payment_status import PaymentStatus
from app.models.base import Base, CreatedAtMixin, IdMixin, UpdatedAtMixin


class Payment(IdMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="amount_cents_positive"),
        Index("ix_payments_status_created_at", "status", "created_at"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id"), index=True)
    method: Mapped[PaymentMethod] = mapped_column(Enum(PaymentMethod, name="payment_method"))
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status"), default=PaymentStatus.PENDING
    )
    amount_cents: Mapped[int]

    gateway: Mapped[str] = mapped_column(String(20))
    gateway_payment_id: Mapped[str | None] = mapped_column(String(64), unique=True)

    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True)
    # SHA-256 do corpo da requisição, para detectar a mesma chave usada com outro conteúdo.
    request_hash: Mapped[str] = mapped_column(String(64))

    due_date: Mapped[date]
    pix_copy_paste: Mapped[str | None] = mapped_column(Text)
    pix_qr_code_image: Mapped[str | None] = mapped_column(Text)
    pix_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invoice_url: Mapped[str | None] = mapped_column(Text)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
