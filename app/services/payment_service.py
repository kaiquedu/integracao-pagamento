import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domain.errors import (
    IdempotencyKeyReusedError,
    NotFoundError,
    OrderAlreadyHasActivePaymentError,
    PaymentInProgressError,
)
from app.domain.payment_method import PaymentMethod
from app.domain.payment_status import PaymentStatus, check_transition
from app.gateways.base import (
    ChargeRequest,
    CustomerData,
    GatewayError,
    GatewayRejectedError,
    PaymentGateway,
)
from app.models import Order, Payment
from app.schemas.payment import PaymentCreate, PaymentFilters
from app.services.pagination import PageResult, paginate

# Com um pagamento nesses estados o pedido ainda pode ser pago, então não aceitamos outro.
ACTIVE_STATUSES = (PaymentStatus.PENDING, PaymentStatus.PAID, PaymentStatus.EXPIRED)

LOCK_NOT_AVAILABLE = "55P03"

BRAZIL_TIMEZONE = ZoneInfo("America/Sao_Paulo")


@dataclass(frozen=True)
class CreatePaymentResult:
    payment: Payment
    replayed: bool


async def create_payment(
    session: AsyncSession,
    gateway: PaymentGateway,
    data: PaymentCreate,
    idempotency_key: str,
    due_days: int,
) -> CreatePaymentResult:
    request_hash = hashlib.sha256(data.model_dump_json().encode()).hexdigest()

    existing = await _find_by_idempotency_key(session, idempotency_key)
    if existing is not None:
        if existing.request_hash != request_hash:
            raise IdempotencyKeyReusedError()
        # Uma tentativa anterior pode ter parado no meio (ex.: timeout no Asaas).
        # Nesse caso continuamos de onde parou, sem criar uma segunda cobrança.
        payment = await _sync_with_gateway(session, gateway, existing.id, is_retry=True)
        return CreatePaymentResult(payment, replayed=True)

    payment_id = await _create_pending_payment(
        session, data, idempotency_key, request_hash, gateway.name, due_days
    )
    payment = await _sync_with_gateway(session, gateway, payment_id, is_retry=False)
    return CreatePaymentResult(payment, replayed=False)


async def list_payments(session: AsyncSession, filters: PaymentFilters) -> PageResult[Payment]:
    statement = select(Payment)
    if filters.status:
        statement = statement.where(Payment.status.in_(filters.status))
    if filters.created_from:
        statement = statement.where(Payment.created_at >= filters.created_from)
    if filters.created_to:
        statement = statement.where(Payment.created_at < filters.created_to)
    # O id desempata pagamentos criados no mesmo instante, para a ordem não mudar entre páginas.
    statement = statement.order_by(Payment.created_at.desc(), Payment.id.desc())
    return await paginate(session, statement, filters)


async def get_payment(session: AsyncSession, payment_id: uuid.UUID) -> Payment:
    payment = await session.get(Payment, payment_id)
    if payment is None:
        raise NotFoundError("PAYMENT", "Pagamento não encontrado.")
    return payment


async def cancel_payment(
    session: AsyncSession, gateway: PaymentGateway, payment_id: uuid.UUID
) -> Payment:
    payment = await _lock_payment(session, payment_id)
    if not check_transition(payment.status, PaymentStatus.CANCELED):
        await session.commit()
        return payment

    charge_id = payment.gateway_payment_id
    if charge_id is None:
        # Depois de um timeout a cobrança pode existir no Asaas sem termos o id dela.
        charge = await gateway.find_charge_by_reference(str(payment.id))
        charge_id = charge.id if charge else None
    if charge_id is not None:
        await gateway.cancel_charge(charge_id)

    apply_status(payment, PaymentStatus.CANCELED)
    await session.commit()
    return payment


def apply_status(payment: Payment, target: PaymentStatus) -> bool:
    if not check_transition(payment.status, target):
        return False
    payment.status = target
    if target == PaymentStatus.PAID:
        payment.paid_at = datetime.now(UTC)
    return True


async def _find_by_idempotency_key(session: AsyncSession, key: str) -> Payment | None:
    return await session.scalar(select(Payment).where(Payment.idempotency_key == key))


async def _create_pending_payment(
    session: AsyncSession,
    data: PaymentCreate,
    idempotency_key: str,
    request_hash: str,
    gateway_name: str,
    due_days: int,
) -> uuid.UUID:
    # O lock no pedido impede que duas requisições com chaves diferentes criem dois
    # pagamentos para o mesmo pedido ao mesmo tempo.
    order = await session.scalar(select(Order).where(Order.id == data.order_id).with_for_update())
    if order is None:
        raise NotFoundError("ORDER", "Pedido não encontrado.")

    active_payment = await session.scalar(
        select(Payment.id)
        .where(Payment.order_id == order.id, Payment.status.in_(ACTIVE_STATUSES))
        .limit(1)
    )
    if active_payment is not None:
        raise OrderAlreadyHasActivePaymentError()

    payment = Payment(
        id=uuid.uuid4(),
        order_id=order.id,
        method=data.method,
        status=PaymentStatus.PENDING,
        amount_cents=order.amount_cents,
        gateway=gateway_name,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        due_date=_today_in_brazil() + timedelta(days=due_days),
    )
    session.add(payment)
    try:
        # Commit antes de chamar o gateway: se a chamada falhar, o registro e a chave ficam
        # salvos e um retry com a mesma Idempotency-Key retoma este pagamento.
        await session.commit()
    except IntegrityError as exc:
        # Outra requisição com a mesma Idempotency-Key gravou primeiro.
        await session.rollback()
        raise PaymentInProgressError() from exc
    return payment.id


async def _sync_with_gateway(
    session: AsyncSession, gateway: PaymentGateway, payment_id: uuid.UUID, is_retry: bool
) -> Payment:
    payment = await _lock_payment(session, payment_id)
    if not _needs_gateway_sync(payment):
        await session.commit()
        return payment

    result = await session.scalars(
        select(Order).where(Order.id == payment.order_id).options(selectinload(Order.customer))
    )
    order = result.one()
    customer = order.customer

    try:
        if customer.gateway_customer_id is None:
            customer.gateway_customer_id = await gateway.create_customer(
                CustomerData(
                    name=customer.name,
                    email=customer.email,
                    cpf=customer.cpf,
                    external_reference=str(customer.id),
                )
            )

        if payment.gateway_payment_id is None:
            charge = None
            if is_retry:
                charge = await gateway.find_charge_by_reference(str(payment.id))
            if charge is None:
                charge = await gateway.create_charge(
                    ChargeRequest(
                        gateway_customer_id=customer.gateway_customer_id,
                        method=payment.method,
                        amount_cents=payment.amount_cents,
                        due_date=payment.due_date,
                        description=f"Pedido {order.id}",
                        external_reference=str(payment.id),
                    )
                )
            payment.gateway_payment_id = charge.id
            payment.invoice_url = charge.invoice_url
            if charge.status is not None:
                apply_status(payment, charge.status)

        if payment.method == PaymentMethod.PIX and payment.pix_copy_paste is None:
            try:
                qr_code = await gateway.get_pix_qr_code(payment.gateway_payment_id)
            except GatewayRejectedError as exc:
                # A cobrança já existe; a recusa aqui é configuração da conta (ex.: sem chave
                # Pix), não um dado inválido do cliente.
                raise GatewayError("O gateway não gerou o QR Code PIX.") from exc
            payment.pix_copy_paste = qr_code.copy_paste
            payment.pix_qr_code_image = qr_code.image_base64
            payment.pix_expires_at = qr_code.expires_at.astimezone(UTC)

    except GatewayRejectedError as exc:
        if payment.gateway_payment_id is None:
            apply_status(payment, PaymentStatus.FAILED)
            payment.failure_reason = _describe_rejection(exc)
        raise
    finally:
        # Salva o que deu certo até aqui (ex.: id do cliente no gateway) mesmo se algo falhou.
        await session.commit()

    return payment


async def _lock_payment(session: AsyncSession, payment_id: uuid.UUID) -> Payment:
    try:
        payment = await session.scalar(
            select(Payment)
            .where(Payment.id == payment_id)
            .with_for_update(nowait=True)
            .execution_options(populate_existing=True)
        )
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) == LOCK_NOT_AVAILABLE:
            await session.rollback()
            raise PaymentInProgressError() from exc
        raise
    if payment is None:
        raise NotFoundError("PAYMENT", "Pagamento não encontrado.")
    return payment


def _needs_gateway_sync(payment: Payment) -> bool:
    if payment.status != PaymentStatus.PENDING:
        return False
    if payment.gateway_payment_id is None:
        return True
    return payment.method == PaymentMethod.PIX and payment.pix_copy_paste is None


def _describe_rejection(exc: GatewayRejectedError) -> str:
    descriptions = [str(item["description"]) for item in exc.details if item.get("description")]
    return "; ".join(descriptions) or str(exc)


def _today_in_brazil() -> date:
    # O vencimento é uma data do calendário do Asaas; usar UTC gera um dia a mais à noite.
    return datetime.now(BRAZIL_TIMEZONE).date()
