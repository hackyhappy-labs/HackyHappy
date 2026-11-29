from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ReservationRow(Base):
    __tablename__ = "reservations"
    __table_args__ = (Index("ix_reservations_kind_status", "kind", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    reservation_type: Mapped[str] = mapped_column(String(32), nullable=False, default="other")
    user_request: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reservation_details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    rail_request: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    business_type: Mapped[str] = mapped_column(String(24), nullable=False, default="other")
    entity_id: Mapped[str | None] = mapped_column(ForeignKey("business_entities.id"), nullable=True)
    booking_request: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    phone_approval_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="not_requested"
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    confirmation_evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    cancellation_evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ReservationEventRow(Base):
    __tablename__ = "reservation_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    reservation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    actor: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BusinessEntityRow(Base):
    __tablename__ = "business_entities"
    __table_args__ = (Index("ix_business_entities_type_name", "business_type", "name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(16), nullable=False)
    address_or_region: Mapped[str] = mapped_column(String(240), nullable=False)
    business_type: Mapped[str] = mapped_column(String(24), nullable=False)
    phone_source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    phone_source: Mapped[str | None] = mapped_column(String(240), nullable=True)
    search_source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    searched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_verified: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PhoneCallPlanRow(Base):
    __tablename__ = "phone_call_plans"
    __table_args__ = (Index("ix_phone_call_plans_entity", "entity_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    reservation_id: Mapped[str] = mapped_column(
        ForeignKey("reservations.id"), unique=True, nullable=False
    )
    entity_id: Mapped[str] = mapped_column(ForeignKey("business_entities.id"), nullable=False)
    entity: Mapped[BusinessEntityRow] = relationship()
    reservation_inquiry: Mapped[str] = mapped_column(Text, nullable=False)
    call_script: Mapped[str] = mapped_column(Text, nullable=False)
    questions: Mapped[list] = mapped_column(JSON, nullable=False)
    price_and_condition_limits: Mapped[str] = mapped_column(Text, nullable=False)
    accept_alternatives: Mapped[bool] = mapped_column(nullable=False, default=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="ko-KR")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PhoneApprovalRow(Base):
    __tablename__ = "phone_approval_records"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    call_plan_id: Mapped[str] = mapped_column(
        ForeignKey("phone_call_plans.id"), unique=True, nullable=False
    )
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    decided_by: Mapped[str] = mapped_column(String(120), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    phone_snapshot: Mapped[str] = mapped_column(String(16), nullable=False)
    call_plan_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class PhoneApprovalHistoryRow(Base):
    __tablename__ = "phone_approval_history"
    __table_args__ = (
        Index(
            "ix_phone_approval_history_plan_decided",
            "call_plan_id",
            "decided_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    call_plan_id: Mapped[str] = mapped_column(
        ForeignKey("phone_call_plans.id"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    decided_by: Mapped[str] = mapped_column(String(120), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    phone_snapshot: Mapped[str] = mapped_column(String(16), nullable=False)
    call_plan_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class PhoneCallPlanEventRow(Base):
    __tablename__ = "phone_call_plan_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    call_plan_id: Mapped[str] = mapped_column(
        ForeignKey("phone_call_plans.id"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    actor: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PhoneCallRow(Base):
    __tablename__ = "phone_calls"
    __table_args__ = (
        Index("ix_phone_calls_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    reservation_id: Mapped[str] = mapped_column(
        ForeignKey("reservations.id"), unique=True, nullable=False
    )
    call_plan_id: Mapped[str] = mapped_column(
        ForeignKey("phone_call_plans.id"), unique=True, nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    twilio_call_sid: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    provider_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    initiated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    availability: Mapped[str] = mapped_column(
        String(24), nullable=False, default="unknown"
    )
    booking_confirmed: Mapped[bool | None] = mapped_column(nullable=True)
    alternative_schedule: Mapped[str | None] = mapped_column(Text, nullable=True)
    reservation_reference: Mapped[str | None] = mapped_column(String(240), nullable=True)
    requires_review: Mapped[bool] = mapped_column(nullable=False, default=False)
    failure_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    conversation_state: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    external_request_sent: Mapped[bool] = mapped_column(nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class PhoneCallWebhookEventRow(Base):
    __tablename__ = "phone_call_webhook_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    phone_call_id: Mapped[str] = mapped_column(
        ForeignKey("phone_calls.id"), nullable=False, index=True
    )
    event_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TelegramConversationRow(Base):
    __tablename__ = "telegram_conversations"

    telegram_user_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    request_id: Mapped[str] = mapped_column(
        String(36), unique=True, nullable=False, default=lambda: str(uuid4())
    )
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    reservation_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    user_request: Mapped[str] = mapped_column(Text, nullable=False, default="")
    collected_information: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    missing_fields: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    intake_form: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    reservation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TelegramUpdateRow(Base):
    __tablename__ = "telegram_updates"

    update_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class NotificationOutboxRow(Base):
    __tablename__ = "notification_outbox"
    __table_args__ = (
        UniqueConstraint(
            "event_key", "recipient_chat_id", "action", name="uq_notification_delivery"
        ),
        Index("ix_notification_outbox_ready", "status", "available_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    event_key: Mapped[str] = mapped_column(String(160), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient_chat_id: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(nullable=False, default=0)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProviderApprovalRow(Base):
    __tablename__ = "provider_approvals"
    __table_args__ = (
        Index("ix_provider_approvals_reservation_created", "reservation_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    reservation_id: Mapped[str] = mapped_column(
        ForeignKey("reservations.id"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    operation: Mapped[str] = mapped_column(String(24), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    reservation_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    target_operation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    change_request: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    decided_by: Mapped[str] = mapped_column(String(120), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProviderOperationRow(Base):
    __tablename__ = "provider_operations"
    __table_args__ = (
        Index("ix_provider_operations_reservation_created", "reservation_id", "created_at"),
        Index(
            "uq_provider_operations_one_active_per_reservation",
            "reservation_id",
            unique=True,
            sqlite_where=text(
                "status IN ('queued', 'dispatching', 'submitted', 'pending_confirmation', 'unknown')"
            ),
            postgresql_where=text(
                "status IN ('queued', 'dispatching', 'submitted', 'pending_confirmation', 'unknown')"
            ),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    reservation_id: Mapped[str] = mapped_column(
        ForeignKey("reservations.id"), nullable=False
    )
    approval_id: Mapped[str] = mapped_column(
        ForeignKey("provider_approvals.id"), unique=True, nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    operation: Mapped[str] = mapped_column(String(24), nullable=False)
    attempt: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    provider_reference: Mapped[str | None] = mapped_column(String(240), nullable=True)
    reservation_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_request_sent: Mapped[bool | None] = mapped_column(nullable=True, default=False)
    failure_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
