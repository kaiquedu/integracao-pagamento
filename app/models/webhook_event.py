from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import DateTime, Enum, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin


class WebhookEventResult(StrEnum):
    PROCESSED = "PROCESSED"
    IGNORED = "IGNORED"


class WebhookEvent(IdMixin, Base):
    __tablename__ = "webhook_events"

    # Id do evento no gateway. O unique é o que garante o dedupe de entregas repetidas.
    event_id: Mapped[str] = mapped_column(String(120), unique=True)
    event_type: Mapped[str] = mapped_column(String(60))
    gateway_payment_id: Mapped[str | None] = mapped_column(String(64), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[WebhookEventResult] = mapped_column(
        Enum(WebhookEventResult, name="webhook_event_result")
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
