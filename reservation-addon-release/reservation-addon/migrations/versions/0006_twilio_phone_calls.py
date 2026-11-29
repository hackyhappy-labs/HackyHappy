"""Persist Twilio call attempts and idempotent callback events."""

from alembic import op
import sqlalchemy as sa

revision = "0006_twilio_phone_calls"
down_revision = "0005_user_reservation_ownership"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "phone_calls",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("reservation_id", sa.String(length=36), nullable=False, unique=True),
        sa.Column("call_plan_id", sa.String(length=36), nullable=False, unique=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False, unique=True),
        sa.Column("twilio_call_sid", sa.String(length=64), nullable=True, unique=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("provider_status", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("initiated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("availability", sa.String(length=24), nullable=False),
        sa.Column("booking_confirmed", sa.Boolean(), nullable=True),
        sa.Column("alternative_schedule", sa.Text(), nullable=True),
        sa.Column("reservation_reference", sa.String(length=240), nullable=True),
        sa.Column("requires_review", sa.Boolean(), nullable=False),
        sa.Column("failure_code", sa.String(length=80), nullable=True),
        sa.Column("conversation_state", sa.JSON(), nullable=False),
        sa.Column("external_request_sent", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["reservation_id"], ["reservations.id"]),
        sa.ForeignKeyConstraint(["call_plan_id"], ["phone_call_plans.id"]),
    )
    op.create_index(
        "ix_phone_calls_status_created", "phone_calls", ["status", "created_at"]
    )
    op.create_table(
        "phone_call_webhook_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("phone_call_id", sa.String(length=36), nullable=False),
        sa.Column("event_key", sa.String(length=64), nullable=False, unique=True),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("provider_status", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["phone_call_id"], ["phone_calls.id"]),
    )
    op.create_index(
        "ix_phone_call_webhook_events_phone_call_id",
        "phone_call_webhook_events",
        ["phone_call_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_phone_call_webhook_events_phone_call_id",
        table_name="phone_call_webhook_events",
    )
    op.drop_table("phone_call_webhook_events")
    op.drop_index("ix_phone_calls_status_created", table_name="phone_calls")
    op.drop_table("phone_calls")
