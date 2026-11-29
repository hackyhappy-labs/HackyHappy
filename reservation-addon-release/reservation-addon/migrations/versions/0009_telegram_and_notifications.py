"""Persist Telegram intake conversations and notification deliveries."""

from alembic import op
import sqlalchemy as sa

revision = "0009_telegram_and_notifications"
down_revision = "0008_phone_approval_history_and_language"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "telegram_conversations",
        sa.Column("telegram_user_id", sa.String(length=32), primary_key=True),
        sa.Column("owner_id", sa.String(length=120), nullable=False),
        sa.Column("request_id", sa.String(length=36), nullable=False, unique=True),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("reservation_type", sa.String(length=32), nullable=True),
        sa.Column("user_request", sa.Text(), nullable=False),
        sa.Column("collected_information", sa.JSON(), nullable=False),
        sa.Column("missing_fields", sa.JSON(), nullable=False),
        sa.Column("intake_form", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False, unique=True),
        sa.Column("reservation_id", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_telegram_conversations_owner_id",
        "telegram_conversations",
        ["owner_id"],
    )
    op.create_table(
        "telegram_updates",
        sa.Column("update_id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "notification_outbox",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("event_key", sa.String(length=160), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("recipient_chat_id", sa.String(length=32), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "event_key", "recipient_chat_id", "action", name="uq_notification_delivery"
        ),
    )
    op.create_index(
        "ix_notification_outbox_ready",
        "notification_outbox",
        ["status", "available_at", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_notification_outbox_ready", table_name="notification_outbox")
    op.drop_table("notification_outbox")
    op.drop_table("telegram_updates")
    op.drop_index(
        "ix_telegram_conversations_owner_id", table_name="telegram_conversations"
    )
    op.drop_table("telegram_conversations")
