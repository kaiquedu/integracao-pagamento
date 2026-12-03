"""Formato das respostas do Asaas que usamos. Campos extras são ignorados."""

from pydantic import BaseModel, ConfigDict, Field


class AsaasCustomer(BaseModel):
    id: str


class AsaasCharge(BaseModel):
    id: str
    status: str
    deleted: bool = False
    invoice_url: str | None = Field(default=None, alias="invoiceUrl")


class AsaasChargeList(BaseModel):
    data: list[AsaasCharge]


class AsaasPixQrCode(BaseModel):
    encoded_image: str = Field(alias="encodedImage")
    payload: str
    expiration_date: str = Field(alias="expirationDate")


class AsaasDeletedCharge(BaseModel):
    id: str
    deleted: bool


class AsaasWebhookPayment(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1, max_length=64)


class AsaasWebhookEvent(BaseModel):
    # extra="allow" mantém o payload completo para guardarmos como recebido.
    model_config = ConfigDict(
        extra="allow",
        json_schema_extra={
            "examples": [
                {
                    "id": "evt_05b708f961d739ea7eba7e4db318f621&368604920",
                    "event": "PAYMENT_RECEIVED",
                    "dateCreated": "2026-12-03 16:45:03",
                    "payment": {
                        "object": "payment",
                        "id": "pay_0_42wf5bwuuf685i",
                        "status": "RECEIVED",
                        "value": 49.9,
                        "billingType": "PIX",
                        "externalReference": "6f1c2b9e-8d4a-4f3b-9c2e-1a7d5e3f8b20",
                    },
                }
            ]
        },
    )

    id: str = Field(min_length=1, max_length=120, description="Id único do evento no Asaas.")
    event: str = Field(min_length=1, max_length=60, examples=["PAYMENT_RECEIVED"])
    payment: AsaasWebhookPayment | None = None
