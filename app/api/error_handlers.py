import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.domain.errors import (
    DomainError,
    IdempotencyKeyReusedError,
    InvalidStatusTransitionError,
    NotFoundError,
    OrderAlreadyHasActivePaymentError,
    PaymentInProgressError,
    ProductInactiveError,
)
from app.gateways.base import GatewayError, GatewayRejectedError, GatewayTimeoutError

logger = logging.getLogger(__name__)

DOMAIN_ERROR_STATUS: dict[type[DomainError], int] = {
    NotFoundError: 404,
    InvalidStatusTransitionError: 409,
    ProductInactiveError: 409,
    OrderAlreadyHasActivePaymentError: 409,
    PaymentInProgressError: 409,
    IdempotencyKeyReusedError: 422,
}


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


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, handle_domain_error)  # type: ignore[arg-type]
    app.add_exception_handler(GatewayError, handle_gateway_error)  # type: ignore[arg-type]
