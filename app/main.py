from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import health
from app.database import engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()


app = FastAPI(
    title="Integração de Pagamento",
    description="API de pagamentos de uma loja de produtos digitais, integrada ao Asaas.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(health.router)
