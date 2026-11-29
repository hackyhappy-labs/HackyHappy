"""Add provider approval and operation records."""

from alembic import op
import sqlalchemy as sa

revision = "0007_provider_operations"
down_revision = "0006_twilio_phone_calls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "provider_approvals",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("reservation_id", sa.String(length=36), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False, unique=True),
        sa.Column("operation", sa.String(length=24), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("reservation_snapshot_hash", sa.String(length=64), nullable=False),
        sa.Column("target_operation_id", sa.String(length=36), nullable=True),
        sa.Column("change_request", sa.JSON(), nullable=False),
        sa.Column("decided_by", sa.String(length=120), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["reservation_id"], ["reservations.id"]),
    )
    op.create_index(
        "ix_provider_approvals_reservation_created",
        "provider_approvals",
        ["reservation_id", "created_at"],
    )
    op.create_table(
        "provider_operations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("reservation_id", sa.String(length=36), nullable=False),
        sa.Column("approval_id", sa.String(length=36), nullable=False, unique=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False, unique=True),
        sa.Column("operation", sa.String(length=24), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("provider_status", sa.String(length=24), nullable=True),
        sa.Column("provider_reference", sa.String(length=240), nullable=True),
        sa.Column("reservation_number", sa.String(length=120), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("external_request_sent", sa.Boolean(), nullable=True),
        sa.Column("failure_code", sa.String(length=80), nullable=True),
        sa.Column("evidence", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["reservation_id"], ["reservations.id"]),
        sa.ForeignKeyConstraint(["approval_id"], ["provider_approvals.id"]),
    )
    op.create_index(
        "ix_provider_operations_reservation_created",
        "provider_operations",
        ["reservation_id", "created_at"],
    )
    op.create_index(
        "uq_provider_operations_one_active_per_reservation",
        "provider_operations",
        ["reservation_id"],
        unique=True,
        sqlite_where=sa.text(
            "status IN ('queued', 'dispatching', 'submitted', 'pending_confirmation', 'unknown')"
        ),
        postgresql_where=sa.text(
            "status IN ('queued', 'dispatching', 'submitted', 'pending_confirmation', 'unknown')"
        ),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_provider_operations_one_active_per_reservation",
        table_name="provider_operations",
    )
    op.drop_index(
        "ix_provider_operations_reservation_created", table_name="provider_operations"
    )
    op.drop_table("provider_operations")
    op.drop_index(
        "ix_provider_approvals_reservation_created", table_name="provider_approvals"
    )
    op.drop_table("provider_approvals")
