import httpx


async def test_openapi_uses_standard_error_format(client: httpx.AsyncClient) -> None:
    spec = (await client.get("/openapi.json")).json()

    # Se aparecer, alguma rota documenta o 422 padrão do FastAPI, diferente do que devolvemos.
    assert "HTTPValidationError" not in spec["components"]["schemas"]
    for path, operations in spec["paths"].items():
        for method, operation in operations.items():
            for status_code, response in operation["responses"].items():
                if status_code.startswith(("4", "5")) and path != "/health":
                    schema = response["content"]["application/json"]["schema"]
                    assert schema == {"$ref": "#/components/schemas/ErrorResponse"}, (
                        f"{method.upper()} {path} {status_code}"
                    )


async def test_create_payment_documents_all_status_codes(client: httpx.AsyncClient) -> None:
    spec = (await client.get("/openapi.json")).json()

    operation = spec["paths"]["/payments"]["post"]

    assert set(operation["responses"]) == {
        "200",
        "201",
        "400",
        "401",
        "404",
        "409",
        "422",
        "502",
        "504",
    }
    header = next(param for param in operation["parameters"] if param["in"] == "header")
    assert header["name"] == "Idempotency-Key"
    assert header["required"] is True


async def test_swagger_ui_is_served(client: httpx.AsyncClient) -> None:
    response = await client.get("/docs")

    assert response.status_code == 200
    assert "swagger-ui" in response.text
