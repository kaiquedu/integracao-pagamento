"""Formato das respostas do Asaas que usamos. Campos extras são ignorados."""

from pydantic import BaseModel, Field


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
