import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

# Preenchido pelo middleware a cada requisição; o formatter inclui em todo log dela.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

SENSITIVE_KEYS = {
    "access_token",
    "asaas-access-token",
    "x-api-key",
    "api_key",
    "authorization",
    "token",
    "password",
    "cpf",
    "cpfcnpj",
    "email",
}

# Segunda camada de proteção: mascara dados sensíveis que apareçam dentro de textos livres,
# como a mensagem de uma exceção.
TEXT_PATTERNS = [
    (re.compile(r"\$aact_\w+"), "[ASAAS_KEY]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[EMAIL]"),
    (re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), "[CPF]"),
]

# Atributos padrão de todo LogRecord. O que sobrar veio do extra={...} de quem logou.
# color_message é uma cópia com cores de terminal que o uvicorn adiciona.
STANDARD_ATTRIBUTES = set(logging.makeLogRecord({}).__dict__) | {
    "message",
    "asctime",
    "color_message",
}


def mask_text(text: str) -> str:
    for pattern, replacement in TEXT_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def sanitize(value: Any, key: str | None = None) -> Any:
    if key is not None and key.lower() in SENSITIVE_KEYS:
        return "***"
    if isinstance(value, dict):
        return {k: sanitize(v, str(k)) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [sanitize(item) for item in value]
    if isinstance(value, str):
        return mask_text(value)
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": mask_text(record.getMessage()),
        }
        request_id = request_id_var.get()
        if request_id is not None:
            entry["request_id"] = request_id
        for key, value in record.__dict__.items():
            if key not in STANDARD_ATTRIBUTES:
                entry[key] = sanitize(value, key)
        if record.exc_info:
            entry["exception"] = mask_text(self.formatException(record.exc_info))
        return json.dumps(entry, default=str, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)

    # O uvicorn configura os próprios handlers em texto; fazemos os logs dele passarem
    # pelo root para sair no mesmo formato JSON.
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True

    # O log de acesso do uvicorn e o do httpx repetiriam o que o middleware e o client do
    # gateway já registram com mais contexto.
    access_logger = logging.getLogger("uvicorn.access")
    access_logger.handlers = []
    access_logger.propagate = False
    logging.getLogger("httpx").setLevel(logging.WARNING)
