import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from app.logging_config import request_id_var

logger = logging.getLogger("app.access")

# Aceita o X-Request-ID de quem chama (ex.: um proxy) só se for um valor simples,
# para não deixar texto arbitrário entrar nos logs.
VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


async def request_context_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    incoming = request.headers.get("X-Request-ID")
    request_id = incoming if incoming and VALID_REQUEST_ID.match(incoming) else uuid.uuid4().hex
    # Não resetamos a variável no fim: o handler de erro 500 roda depois deste middleware
    # e também precisa do request_id. Cada requisição tem o próprio contexto, então um
    # valor não vaza para outra.
    request_id_var.set(request_id)

    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        # Só o path, sem query string, e nunca headers ou body.
        logger.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000),
            },
        )


async def security_headers_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    return response
