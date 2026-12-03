import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain.errors import (
    DomainError,
    IdempotencyKeyReusedError,
    InvalidApiKeyError,
    InvalidStatusTransitionError,
    InvalidWebhookTokenError,
    NotFoundError,
    OrderAlreadyHasActivePaymentError,
    PaymentInProgressError,
    ProductInactiveError,
)
from app.gateways.base import GatewayError, GatewayRejectedError, GatewayTimeoutError

logger = logging.getLogger(__name__)

DOMAIN_ERROR_STATUS: dict[type[DomainError], int] = {
    InvalidApiKeyError: 401,
    InvalidWebhookTokenError: 401,
    NotFoundError: 404,
    InvalidStatusTransitionError: 409,
    ProductInactiveError: 409,
    OrderAlreadyHasActivePaymentError: 409,
    PaymentInProgressError: 409,
    IdempotencyKeyReusedError: 422,
}

HTTP_ERROR_CODES = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}


def error_response(status_code: int, code: str, message: str, details: Any = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details}},
    )


async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
    status_code = DOMAIN_ERROR_STATUS.get(type(exc), 400)
    return error_response(status_code, exc.code, exc.message, exc.details)


async def handle_gateway_error(request: Request, exc: GatewayError) -> JSONResponse:
    if isinstance(exc, GatewayRejectedError):
        return error_response(422, "GATEWAY_REJECTED", str(exc), exc.details)
    if isinstance(exc, GatewayTimeoutError):
        logger.warning("gateway timeout", extra={"path": request.url.path})
        return error_response(504, "GATEWAY_TIMEOUT", str(exc))
    logger.error("gateway error", extra={"path": request.url.path, "reason": str(exc)})
    return error_response(502, "GATEWAY_ERROR", str(exc))


async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()

    if any(error["type"] == "json_invalid" for error in errors):
        return error_response(400, "MALFORMED_JSON", "O corpo da requisição não é um JSON válido.")

    header_errors = [error for error in errors if error["loc"][0] == "header"]
    if header_errors:
        names = sorted({str(error["loc"][1]) for error in header_errors})
        return error_response(
            400,
            "INVALID_HEADER",
            f"Header ausente ou inválido: {', '.join(names)}.",
            [_describe_field_error(error) for error in header_errors],
        )

    return error_response(
        422,
        "VALIDATION_ERROR",
        "Dados de entrada inválidos.",
        [_describe_field_error(error) for error in errors],
    )


async def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = HTTP_ERROR_CODES.get(exc.status_code, "HTTP_ERROR")
    return error_response(exc.status_code, code, str(exc.detail))


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # O stack trace vai só para o log; o cliente recebe uma mensagem genérica.
    logger.exception("erro inesperado", extra={"path": request.url.path})
    return error_response(500, "INTERNAL_ERROR", "Erro interno. Tente novamente mais tarde.")


def _describe_field_error(error: dict[str, Any]) -> dict[str, str]:
    # Não devolvemos o "input" que o FastAPI incluiria: ele repetiria o valor enviado,
    # que pode ser um CPF ou e-mail.
    location = [str(part) for part in error["loc"] if part not in ("body", "query", "path")]
    message = str(error["msg"]).removeprefix("Value error, ")
    return {"field": ".".join(location), "message": message, "type": str(error["type"])}


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, handle_domain_error)  # type: ignore[arg-type]
    app.add_exception_handler(GatewayError, handle_gateway_error)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, handle_validation_error)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, handle_http_error)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, handle_unexpected_error)
