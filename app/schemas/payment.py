import uuid
from datetime import date, datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.domain.payment_method import PaymentMethod
from app.domain.payment_status import PaymentStatus
from app.models import Payment
from app.schemas.pagination import PageParams

PAYMENT_EXAMPLE = {
    "id": "6f1c2b9e-8d4a-4f3b-9c2e-1a7d5e3f8b20",
    "order_id": "c3d9a1f2-7b6e-4c5d-8a9b-0e1f2a3b4c5d",
    "method": "PIX",
    "status": "PENDING",
    "amount_cents": 4990,
    "due_date": "2026-12-04",
    "gateway_payment_id": "pay_0_42wf5bwuuf685i",
    "invoice_url": "https://sandbox.asaas.com/i/42wf5bwuuf685i",
    "pix": {
        "copy_paste": "00020101021226820014br.gov.bcb.pix2560pix-h.asaas.com/qr/cobv/...",
        "qr_code_image": "iVBORw0KGgoAAAANSUhEUgAA...",
        "expires_at": "2027-12-05T02:59:59Z",
    },
    "failure_reason": None,
    "paid_at": None,
    "created_at": "2026-12-03T14:05:00Z",
    "updated_at": "2026-12-03T14:05:01Z",
}


class PaymentFilters(PageParams):
    status: list[PaymentStatus] | None = Field(
        default=None, description="Repita o parâmetro para filtrar por vários status."
    )
    created_from: AwareDatetime | None = Field(
        default=None,
        description="Criados a partir deste instante, inclusive. Informe o fuso, ex.: "
        "`2026-12-01T00:00:00-03:00`.",
    )
    created_to: AwareDatetime | None = Field(
        default=None, description="Criados antes deste instante (exclusivo)."
    )

    @model_validator(mode="after")
    def check_period(self) -> "PaymentFilters":
        if self.created_from and self.created_to and self.created_from >= self.created_to:
            raise ValueError("created_from deve ser anterior a created_to.")
        return self


class PaymentCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"order_id": "c3d9a1f2-7b6e-4c5d-8a9b-0e1f2a3b4c5d", "method": "PIX"}]
        }
    )

    order_id: uuid.UUID
    method: PaymentMethod = Field(description="PIX ou BOLETO.")


class PixData(BaseModel):
    copy_paste: str = Field(description="Código Pix copia e cola.")
    qr_code_image: str = Field(description="Imagem PNG do QR Code em base64.")
    expires_at: datetime | None


class PaymentResponse(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [PAYMENT_EXAMPLE]})

    id: uuid.UUID
    order_id: uuid.UUID
    method: PaymentMethod
    status: PaymentStatus = Field(
        description=(
            "PENDING -> PAID | FAILED | CANCELED | EXPIRED; EXPIRED -> PAID | CANCELED; "
            "PAID -> REFUNDED. FAILED, CANCELED e REFUNDED são finais."
        )
    )
    amount_cents: int = Field(description="Valor em centavos.")
    due_date: date
    gateway_payment_id: str | None = Field(description="Id da cobrança no Asaas.")
    invoice_url: str | None = Field(description="Fatura do Asaas (boleto ou página de pagamento).")
    pix: PixData | None = Field(description="Preenchido apenas para PIX.")
    failure_reason: str | None = Field(description="Motivo da recusa quando o status é FAILED.")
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
