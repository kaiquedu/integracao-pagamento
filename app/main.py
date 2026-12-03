from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app.api.docs import error_doc
from app.api.error_handlers import register_error_handlers
from app.api.middleware import request_context_middleware, security_headers_middleware
from app.api.routes import health, orders, payments, products, webhooks
from app.api.security import require_api_key
from app.config import get_settings
from app.database import engine
from app.gateways.asaas.client import AsaasGateway, build_asaas_http_client
from app.logging_config import configure_logging

configure_logging(get_settings().log_level)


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

**Autenticação:** envie o header `X-API-Key` (botão **Authorize**). `/health` e o webhook não
usam essa chave; o webhook valida o token próprio do Asaas.

**Valores** são sempre inteiros em centavos (`4990` = R$ 49,90).

**Erros** seguem um único formato:

```json
{"error": {"code": "PAYMENT_NOT_FOUND", "message": "Pagamento não encontrado.", "details": null}}
```
"""

# O maior body legítimo é o webhook do Asaas, com poucos KB. Sem limite, a API leria
# bodies de qualquer tamanho para a memória antes mesmo de checar a autenticação.
MAX_BODY_SIZE = 1024 * 1024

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
    max_body_size=MAX_BODY_SIZE,
    lifespan=lifespan,
)

PROTECTED = {
    "dependencies": [Depends(require_api_key)],
    "responses": {
        401: error_doc(
            "Header X-API-Key ausente ou inválido.",
            ("UNAUTHORIZED", "Header X-API-Key ausente ou inválido.", None),
        )
    },
}

register_error_handlers(app)
app.middleware("http")(request_context_middleware)
app.middleware("http")(security_headers_middleware)
app.include_router(health.router)
app.include_router(products.router, **PROTECTED)
app.include_router(orders.router, **PROTECTED)
app.include_router(payments.router, **PROTECTED)
app.include_router(webhooks.router)
