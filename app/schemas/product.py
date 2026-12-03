import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

# O Asaas recusa cobranças abaixo de R$ 5,00 (confirmado no sandbox).
MIN_PRICE_CENTS = 500

PRODUCT_EXAMPLE = {
    "name": "Ebook: APIs com FastAPI",
    "description": "PDF com 120 páginas e código de exemplo.",
    "price_cents": 4990,
}


class ProductCreate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True, json_schema_extra={"examples": [PRODUCT_EXAMPLE]}
    )

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    # strict recusa "1990" e 19.9: dinheiro só entra como inteiro em centavos.
    price_cents: int = Field(
        strict=True,
        ge=MIN_PRICE_CENTS,
        le=100_000_000,
        description="Preço em centavos (inteiro). Mínimo 500 (R$ 5,00), exigido pelo Asaas.",
    )


class ProductResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "0b8e8c43-5f0e-4a7e-9a55-2f1f7a3c9d10",
                    **PRODUCT_EXAMPLE,
                    "active": True,
                    "created_at": "2026-12-03T14:00:00Z",
                }
            ]
        },
    )

    id: uuid.UUID
    name: str
    description: str | None
    price_cents: int = Field(description="Preço em centavos.")
    active: bool = Field(description="Produtos inativos não aceitam novos pedidos.")
    created_at: datetime
