from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.error_handlers import register_error_handlers
from app.api.routes import health, orders, payments, products
from app.config import get_settings
from app.database import engine
from app.gateways.asaas.client import AsaasGateway, build_asaas_http_client


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Um único client HTTP para a aplicação inteira, reaproveitando conexões com o Asaas.
    http_client = build_asaas_http_client(get_settings())
    app.state.gateway = AsaasGateway(http_client)
    yield
    await http_client.aclose()
    await engine.dispose()


app = FastAPI(
    title="Integração de Pagamento",
    description="API de pagamentos de uma loja de produtos digitais, integrada ao Asaas.",
    version="0.1.0",
    lifespan=lifespan,
)

register_error_handlers(app)
app.include_router(health.router)
app.include_router(products.router)
app.include_router(orders.router)
app.include_router(payments.router)
