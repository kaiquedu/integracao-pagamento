from fastapi import FastAPI

app = FastAPI(
    title="Integração de Pagamento",
    description="API de pagamentos de uma loja de produtos digitais, integrada ao Asaas.",
    version="0.1.0",
)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
