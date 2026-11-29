"""Add common reservation type and request fields."""
from alembic import op
import sqlalchemy as sa

revision = "0003_unified_reservation_engine"
down_revision = "0002_business_phone_approval"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("reservations") as batch_op:
        batch_op.add_column(sa.Column("reservation_type", sa.String(length=32), nullable=False, server_default="other"))
        batch_op.add_column(sa.Column("user_request", sa.Text(), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("reservation_details", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("rail_request", sa.JSON(), nullable=True))

    op.execute(
        """
        UPDATE reservations
        SET reservation_type = CASE
          WHEN kind = 'rail' AND lower(provider) IN ('srt', 'sr') THEN 'rail_srt'
          WHEN kind = 'rail' THEN 'rail_korail'
          WHEN business_type = 'hotel' THEN 'hotel'
          WHEN business_type = 'restaurant' THEN 'restaurant'
          WHEN business_type = 'hospital' THEN 'hospital'
          ELSE 'other'
        END
        """
    )
    op.execute("UPDATE reservations SET reservation_details = details WHERE reservation_details IS NULL")


def downgrade() -> None:
    with op.batch_alter_table("reservations") as batch_op:
        batch_op.drop_column("rail_request")
        batch_op.drop_column("reservation_details")
        batch_op.drop_column("user_request")
        batch_op.drop_column("reservation_type")
