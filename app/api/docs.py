"""Respostas de erro documentadas no OpenAPI, no mesmo formato que os handlers devolvem."""

from typing import Any

from app.schemas.error import ErrorResponse

ResponseDocs = dict[int | str, dict[str, Any]]


def error_doc(description: str, *examples: tuple[str, str, Any]) -> dict[str, Any]:
    named_examples = {
        code: {
            "summary": code,
            "value": {"error": {"code": code, "message": message, "details": details}},
        }
        for code, message, details in examples
    }
    return {
        "model": ErrorResponse,
        "description": description,
        "content": {"application/json": {"examples": named_examples}},
    }


VALIDATION_EXAMPLE = (
    "VALIDATION_ERROR",
    "Dados de entrada inválidos.",
    [{"field": "customer.cpf", "message": "CPF inválido.", "type": "value_error"}],
)

VALIDATION_ERROR = {422: error_doc("Dados de entrada inválidos.", VALIDATION_EXAMPLE)}

MALFORMED_JSON = {
    400: error_doc(
        "Corpo da requisição não é um JSON válido.",
        ("MALFORMED_JSON", "O corpo da requisição não é um JSON válido.", None),
    )
}


def not_found(resource: str, message: str) -> ResponseDocs:
    return {404: error_doc(message, (f"{resource}_NOT_FOUND", message, None))}


GATEWAY_ERRORS: ResponseDocs = {
    502: error_doc(
        "Falha no gateway de pagamento (indisponível, erro 5xx ou resposta inesperada).",
        ("GATEWAY_ERROR", "O Asaas respondeu com status 503.", None),
    ),
    504: error_doc(
        "O gateway não respondeu a tempo. Repita a requisição com a mesma Idempotency-Key.",
        ("GATEWAY_TIMEOUT", "O Asaas não respondeu dentro do tempo limite.", None),
    ),
}
