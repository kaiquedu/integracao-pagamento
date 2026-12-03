import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_serializer, field_validator

from app.domain.cpf import is_valid_cpf, mask_cpf, normalize_cpf
from app.models import Order
from app.schemas.payment import PaymentResponse

CUSTOMER_EXAMPLE = {"name": "Ana Souza", "email": "ana@example.com", "cpf": "529.982.247-25"}


class CustomerInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    cpf: str = Field(
        description="CPF com ou sem pontuação. Os dígitos verificadores são validados."
    )

    @field_validator("cpf")
    @classmethod
    def validate_cpf(cls, value: str) -> str:
        cpf = normalize_cpf(value)
        if not is_valid_cpf(cpf):
            raise ValueError("CPF inválido.")
        return cpf


class OrderCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"customer": CUSTOMER_EXAMPLE, "product_id": "0b8e8c43-5f0e-4a7e-9a55-2f1f7a3c9d10"}
            ]
        }
    )

    customer: CustomerInput = Field(description="Clientes são identificados pelo CPF.")
    product_id: uuid.UUID


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    cpf: str = Field(description="Sempre mascarado na resposta.")

    @field_serializer("cpf")
    def serialize_cpf(self, cpf: str) -> str:
        return mask_cpf(cpf)


class OrderResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": "c3d9a1f2-7b6e-4c5d-8a9b-0e1f2a3b4c5d",
                    "product_id": "0b8e8c43-5f0e-4a7e-9a55-2f1f7a3c9d10",
                    "amount_cents": 4990,
                    "customer": {
                        "id": "9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d",
                        "name": "Ana Souza",
                        "email": "ana@example.com",
                        "cpf": "***.982.247-**",
                    },
                    "payments": [],
                    "created_at": "2026-12-03T14:02:00Z",
                }
            ]
        }
    )

    id: uuid.UUID
    product_id: uuid.UUID
    amount_cents: int = Field(description="Preço do produto no momento do pedido, em centavos.")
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
