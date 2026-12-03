import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

# O Asaas recusa cobranças abaixo de R$ 5,00 (confirmado no sandbox).
MIN_PRICE_CENTS = 500


class ProductCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    # strict recusa "1990" e 19.9: dinheiro só entra como inteiro em centavos.
    price_cents: int = Field(strict=True, ge=MIN_PRICE_CENTS, le=100_000_000)


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    price_cents: int
    active: bool
    created_at: datetime
