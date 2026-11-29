"""Add business directory and phone approval workflow."""
from alembic import op
import sqlalchemy as sa

revision = "0002_business_phone_approval"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "business_entities",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("phone_number", sa.String(length=16), nullable=False),
        sa.Column("address_or_region", sa.String(length=240), nullable=False),
        sa.Column("business_type", sa.String(length=24), nullable=False),
        sa.Column("phone_source_type", sa.String(length=24), nullable=False),
        sa.Column("phone_source", sa.String(length=240), nullable=True),
        sa.Column("search_source_url", sa.String(length=1000), nullable=True),
        sa.Column("searched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("admin_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_business_entities_type_name", "business_entities", ["business_type", "name"])

    with op.batch_alter_table("reservations") as batch_op:
        batch_op.add_column(sa.Column("business_type", sa.String(length=24), nullable=False, server_default="other"))
        batch_op.add_column(sa.Column("entity_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("booking_request", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("phone_approval_status", sa.String(length=40), nullable=False, server_default="not_requested"))
        batch_op.create_foreign_key(
            "fk_reservations_entity_id_business_entities", "business_entities", ["entity_id"], ["id"]
        )

    op.create_table(
        "phone_call_plans",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("reservation_id", sa.String(length=36), nullable=False, unique=True),
        sa.Column("entity_id", sa.String(length=36), nullable=False),
        sa.Column("reservation_inquiry", sa.Text(), nullable=False),
        sa.Column("call_script", sa.Text(), nullable=False),
        sa.Column("questions", sa.JSON(), nullable=False),
        sa.Column("price_and_condition_limits", sa.Text(), nullable=False),
        sa.Column("accept_alternatives", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["reservation_id"], ["reservations.id"]),
        sa.ForeignKeyConstraint(["entity_id"], ["business_entities.id"]),
    )
    op.create_index("ix_phone_call_plans_entity", "phone_call_plans", ["entity_id"])
    op.create_table(
        "phone_approval_records",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("call_plan_id", sa.String(length=36), nullable=False, unique=True),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("decided_by", sa.String(length=120), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("phone_snapshot", sa.String(length=16), nullable=False),
        sa.Column("call_plan_snapshot", sa.JSON(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["call_plan_id"], ["phone_call_plans.id"]),
    )
    op.create_table(
        "phone_call_plan_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("call_plan_id", sa.String(length=36), nullable=False),
        sa.Column("event_type", sa.String(length=60), nullable=False),
        sa.Column("actor", sa.String(length=120), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["call_plan_id"], ["phone_call_plans.id"]),
    )
    op.create_index("ix_phone_call_plan_events_call_plan_id", "phone_call_plan_events", ["call_plan_id"])


def downgrade() -> None:
    op.drop_index("ix_phone_call_plan_events_call_plan_id", table_name="phone_call_plan_events")
    op.drop_table("phone_call_plan_events")
    op.drop_table("phone_approval_records")
    op.drop_index("ix_phone_call_plans_entity", table_name="phone_call_plans")
    op.drop_table("phone_call_plans")
    with op.batch_alter_table("reservations") as batch_op:
        batch_op.drop_constraint("fk_reservations_entity_id_business_entities", type_="foreignkey")
        batch_op.drop_column("phone_approval_status")
        batch_op.drop_column("booking_request")
        batch_op.drop_column("entity_id")
        batch_op.drop_column("business_type")
    op.drop_index("ix_business_entities_type_name", table_name="business_entities")
    op.drop_table("business_entities")
