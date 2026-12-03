import json
import logging
import sys

from app.logging_config import JsonFormatter, mask_text, request_id_var, sanitize


def format_record(message: str, extra: dict | None = None, exc_info: bool = False) -> dict:
    record = logging.makeLogRecord(
        {
            "name": "app.test",
            "levelno": logging.INFO,
            "levelname": "INFO",
            "msg": message,
            "exc_info": sys.exc_info() if exc_info else None,
            **(extra or {}),
        }
    )
    return json.loads(JsonFormatter().format(record))


def test_output_is_json_with_basic_fields() -> None:
    entry = format_record("pagamento criado", {"payment_id": "abc", "status_code": 201})

    assert entry["level"] == "INFO"
    assert entry["logger"] == "app.test"
    assert entry["message"] == "pagamento criado"
    assert entry["payment_id"] == "abc"
    assert entry["status_code"] == 201
    assert entry["timestamp"].endswith("+00:00")


def test_request_id_is_included_when_set() -> None:
    token = request_id_var.set("req-123")
    try:
        assert format_record("x")["request_id"] == "req-123"
    finally:
        request_id_var.reset(token)
    assert "request_id" not in format_record("x")


def test_sensitive_keys_are_masked_at_any_depth() -> None:
    entry = format_record(
        "dados",
        {
            "cpf": "52998224725",
            "headers": {"access_token": "qualquer", "X-API-Key": "chave", "Accept": "json"},
            "customer": {"email": "ana@example.com", "name": "Ana"},
        },
    )

    assert entry["cpf"] == "***"
    assert entry["headers"] == {"access_token": "***", "X-API-Key": "***", "Accept": "json"}
    assert entry["customer"] == {"email": "***", "name": "Ana"}


def test_sensitive_values_inside_text_are_masked() -> None:
    text = "falha para 529.982.247-25 / 52998224725, ana@example.com, chave $aact_hmlg_abc123"

    masked = mask_text(text)

    assert masked == "falha para [CPF] / [CPF], [EMAIL], chave [ASAAS_KEY]"


def test_ids_are_not_masked() -> None:
    for value in (
        "pay_0_42wf5bwuuf685i",
        "6f1c2b9e-8d4a-4f3b-9c2e-1a7d5e3f8b20",
        "cus_000010235640",
    ):
        assert sanitize(value) == value


def test_exception_is_included_and_masked() -> None:
    try:
        raise ValueError("CPF 52998224725 recusado")
    except ValueError:
        entry = format_record("erro", exc_info=True)

    assert "ValueError" in entry["exception"]
    assert "52998224725" not in entry["exception"]
    assert "[CPF]" in entry["exception"]
