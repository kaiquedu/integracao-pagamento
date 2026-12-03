import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_serializer, field_validator

from app.domain.cpf import is_valid_cpf, mask_cpf, normalize_cpf
from app.models import Order
from app.schemas.payment import PaymentResponse


class CustomerInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    cpf: str = Field(description="Aceita com ou sem pontuação.")

    @field_validator("cpf")
    @classmethod
    def validate_cpf(cls, value: str) -> str:
        cpf = normalize_cpf(value)
        if not is_valid_cpf(cpf):
            raise ValueError("CPF inválido.")
        return cpf


class OrderCreate(BaseModel):
    customer: CustomerInput
    product_id: uuid.UUID


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    cpf: str

    @field_serializer("cpf")
    def serialize_cpf(self, cpf: str) -> str:
        return mask_cpf(cpf)


class OrderResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    amount_cents: int
    customer: CustomerResponse
    payments: list[PaymentResponse]
    created_at: datetime

    @classmethod
    def from_model(cls, order: Order) -> "OrderResponse":
        return cls(
            id=order.id,
            product_id=order.product_id,
            amount_cents=order.amount_cents,
            customer=CustomerResponse.model_validate(order.customer),
            payments=[PaymentResponse.from_model(payment) for payment in order.payments],
            created_at=order.created_at,
        )
