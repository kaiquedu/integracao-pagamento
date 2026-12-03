import logging

import httpx
import pytest

from tests.integration.conftest import API_KEY


def access_logs(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.name == "app.access"]


async def test_response_has_generated_request_id(client: httpx.AsyncClient) -> None:
    first = await client.get("/health")
    second = await client.get("/health")

    assert len(first.headers["X-Request-ID"]) == 32
    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]


async def test_valid_incoming_request_id_is_kept(client: httpx.AsyncClient) -> None:
    response = await client.get("/health", headers={"X-Request-ID": "proxy-abc.123"})

    assert response.headers["X-Request-ID"] == "proxy-abc.123"


@pytest.mark.parametrize("incoming", ["com espaco", "x" * 65, "a\nb", "<script>"])
async def test_invalid_incoming_request_id_is_replaced(
    client: httpx.AsyncClient, incoming: str
) -> None:
    response = await client.get("/health", headers={"X-Request-ID": incoming})

    assert response.headers["X-Request-ID"] != incoming
    assert len(response.headers["X-Request-ID"]) == 32


async def test_access_log_has_request_data_without_query_or_headers(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    response = await client.get("/products?email=ana@example.com")

    [record] = access_logs(caplog)
    assert record.method == "GET"
    assert record.path == "/products"
    assert record.status_code == response.status_code
    assert isinstance(record.duration_ms, int)
    logged = str(record.__dict__)
    assert "ana@example.com" not in logged
    assert API_KEY not in logged


async def test_access_log_records_errors(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    await client.get("/nao-existe")

    [record] = access_logs(caplog)
    assert record.status_code == 404
