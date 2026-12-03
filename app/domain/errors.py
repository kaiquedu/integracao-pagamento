class DomainError(Exception):
    """Erro de regra de negócio. A camada de API traduz cada subclasse para um status HTTP."""

    code: str = "DOMAIN_ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidStatusTransitionError(DomainError):
    code = "INVALID_STATUS_TRANSITION"

    def __init__(self, current: str, target: str) -> None:
        super().__init__(f"Não é possível mudar o pagamento de {current} para {target}.")
        self.current = current
        self.target = target
