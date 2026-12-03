from typing import Any

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    code: str = Field(description="Código estável para tratar o erro no cliente.")
    message: str = Field(description="Mensagem legível para pessoas.")
    details: Any = Field(default=None, description="Informações extras, quando houver.")


class ErrorResponse(BaseModel):
    error: ErrorBody
