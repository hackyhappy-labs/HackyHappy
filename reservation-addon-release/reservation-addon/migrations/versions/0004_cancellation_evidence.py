"""Store cancellation evidence separately from booking confirmation evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0004_cancellation_evidence"
down_revision = "0003_unified_reservation_engine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("reservations", sa.Column("cancellation_evidence", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("reservations", "cancellation_evidence")
