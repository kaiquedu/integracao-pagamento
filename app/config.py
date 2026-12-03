from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # hide_input_in_errors evita que um segredo inválido apareça na mensagem de erro.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: str
    api_key: SecretStr = Field(min_length=16)

    asaas_base_url: str = "https://api-sandbox.asaas.com/v3"
    asaas_api_key: SecretStr
    # O Asaas exige que o token do webhook tenha entre 32 e 255 caracteres.
    asaas_webhook_token: SecretStr = Field(min_length=32, max_length=255)
    asaas_timeout_seconds: float = Field(default=10, gt=0)
    asaas_user_agent: str = "integracao-pagamento"

    payment_due_days: int = Field(default=1, ge=0)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
