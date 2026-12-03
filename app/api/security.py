import hmac
from typing import Annotated

from fastapi import Security
from fastapi.security import APIKeyHeader

from app.api.dependencies import SettingsDep
from app.domain.errors import InvalidApiKeyError

# auto_error=False: a falta do header vira o nosso 401 no formato padrão, e não o do FastAPI.
api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="Chave definida em API_KEY no .env.",
)


def tokens_match(received: str | None, expected: str) -> bool:
    # compare_digest leva o mesmo tempo acertando ou errando, o que impede descobrir o
    # valor medindo o tempo de resposta.
    if received is None:
        return False
    return hmac.compare_digest(received.encode(), expected.encode())


def require_api_key(
    settings: SettingsDep, api_key: Annotated[str | None, Security(api_key_header)]
) -> None:
    if not tokens_match(api_key, settings.api_key.get_secret_value()):
        raise InvalidApiKeyError()
