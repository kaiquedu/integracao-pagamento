# Importar todos os models aqui garante que o Alembic enxergue todas as tabelas.
from app.models.base import Base
from app.models.customer import Customer
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.webhook_event import WebhookEvent, WebhookEventResult

__all__ = [
    "Base",
    "Customer",
    "Order",
    "Payment",
    "Product",
    "WebhookEvent",
    "WebhookEventResult",
]
