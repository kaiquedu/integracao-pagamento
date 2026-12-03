from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.error_handlers import register_error_handlers
from app.api.routes import health, orders, payments, products, webhooks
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


DESCRIPTION = """
API de pagamentos de uma loja de produtos digitais, integrada ao sandbox do Asaas.

**Fluxo:** cadastrar produto -> criar pedido -> criar pagamento (PIX ou boleto) -> o Asaas
avisa pelo webhook quando o pagamento muda de status.

**Valores** são sempre inteiros em centavos (`4990` = R$ 49,90).

**Erros** seguem um único formato:

```json
{"error": {"code": "PAYMENT_NOT_FOUND", "message": "Pagamento não encontrado.", "details": null}}
```
"""

TAGS = [
    {"name": "products", "description": "Catálogo de produtos digitais."},
    {"name": "orders", "description": "Pedidos de um produto por um cliente."},
    {"name": "payments", "description": "Pagamentos via PIX ou boleto no Asaas."},
    {"name": "webhooks", "description": "Notificações enviadas pelo Asaas."},
    {"name": "health", "description": "Verificação de saúde para monitoramento e deploy."},
]

app = FastAPI(
    title="Integração de Pagamento",
    description=DESCRIPTION,
    version="0.1.0",
    openapi_tags=TAGS,
    lifespan=lifespan,
)

register_error_handlers(app)
app.include_router(health.router)
app.include_router(products.router)
app.include_router(orders.router)
app.include_router(payments.router)
app.include_router(webhooks.router)
