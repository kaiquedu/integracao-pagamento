class DomainError(Exception):
    """Erro de regra de negócio. A camada de API traduz cada subclasse para um status HTTP."""

    code: str = "DOMAIN_ERROR"

    def __init__(self, message: str, details: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(DomainError):
    def __init__(self, resource: str, message: str) -> None:
        super().__init__(message)
        self.code = f"{resource}_NOT_FOUND"


class InvalidStatusTransitionError(DomainError):
    code = "INVALID_STATUS_TRANSITION"

    def __init__(self, current: str, target: str) -> None:
        super().__init__(
            f"Não é possível mudar o pagamento de {current} para {target}.",
            details={"current_status": str(current), "target_status": str(target)},
        )
        self.current = current
        self.target = target


class ProductInactiveError(DomainError):
    code = "PRODUCT_INACTIVE"

    def __init__(self) -> None:
        super().__init__("O produto não está disponível para venda.")


class OrderAlreadyHasActivePaymentError(DomainError):
    code = "ORDER_ALREADY_HAS_ACTIVE_PAYMENT"

    def __init__(self) -> None:
        super().__init__("O pedido já tem um pagamento pendente, pago ou vencido.")


class PaymentInProgressError(DomainError):
    code = "PAYMENT_IN_PROGRESS"

    def __init__(self) -> None:
        super().__init__("Outra requisição está processando este pagamento. Tente novamente.")


class InvalidApiKeyError(DomainError):
    code = "UNAUTHORIZED"

    def __init__(self) -> None:
        super().__init__("Header X-API-Key ausente ou inválido.")


class InvalidWebhookTokenError(DomainError):
    code = "INVALID_WEBHOOK_TOKEN"

    def __init__(self) -> None:
        super().__init__("Token do webhook ausente ou inválido.")


class IdempotencyKeyReusedError(DomainError):
    code = "IDEMPOTENCY_KEY_REUSED"

    def __init__(self) -> None:
        super().__init__("Esta Idempotency-Key já foi usada com outro conteúdo.")
