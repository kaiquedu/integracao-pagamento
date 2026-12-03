from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Falha na inicialização se faltar alguma variável, em vez de quebrar na primeira requisição.
    get_settings()
    yield


app = FastAPI(
    title="Integração de Pagamento",
    description="API de pagamentos de uma loja de produtos digitais, integrada ao Asaas.",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
