import uuid
from datetime import date, datetime

from pydantic import BaseModel

from app.domain.payment_method import PaymentMethod
from app.domain.payment_status import PaymentStatus
from app.models import Payment


class PaymentCreate(BaseModel):
    order_id: uuid.UUID
    method: PaymentMethod


class PixData(BaseModel):
    copy_paste: str
    qr_code_image: str
    expires_at: datetime | None


class PaymentResponse(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    method: PaymentMethod
    status: PaymentStatus
    amount_cents: int
    due_date: date
    gateway_payment_id: str | None
    invoice_url: str | None
    pix: PixData | None
    failure_reason: str | None
    paid_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, payment: Payment) -> "PaymentResponse":
        pix = None
        if payment.pix_copy_paste and payment.pix_qr_code_image:
            pix = PixData(
                copy_paste=payment.pix_copy_paste,
                qr_code_image=payment.pix_qr_code_image,
                expires_at=payment.pix_expires_at,
            )
        return cls(
            id=payment.id,
            order_id=payment.order_id,
            method=payment.method,
            status=payment.status,
            amount_cents=payment.amount_cents,
            due_date=payment.due_date,
            gateway_payment_id=payment.gateway_payment_id,
            invoice_url=payment.invoice_url,
            pix=pix,
            failure_reason=payment.failure_reason,
            paid_at=payment.paid_at,
            created_at=payment.created_at,
            updated_at=payment.updated_at,
        )
