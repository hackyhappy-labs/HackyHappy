"""Add owner scope to new reservations; leave historical owners unknown."""
from alembic import op
import sqlalchemy as sa

revision = "0005_user_reservation_ownership"
down_revision = "0004_cancellation_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("reservations", sa.Column("owner_id", sa.String(length=120), nullable=True))
    op.create_index("ix_reservations_owner_id", "reservations", ["owner_id"])
    with op.batch_alter_table("reservation_events") as batch_op:
        batch_op.alter_column(
            "actor",
            existing_type=sa.String(length=24),
            type_=sa.String(length=120),
            existing_nullable=False,
        )


def downgrade() -> None:
    # Keep actor widened so populated user IDs are not truncated or make rollback fail.
    op.drop_index("ix_reservations_owner_id", table_name="reservations")
    op.drop_column("reservations", "owner_id")
