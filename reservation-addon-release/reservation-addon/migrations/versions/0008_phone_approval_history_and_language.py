"""Support renewed phone approvals and per-plan voice language."""

from alembic import op
import sqlalchemy as sa

revision = "0008_phone_approval_history_and_language"
down_revision = "0007_provider_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "phone_call_plans",
        sa.Column(
            "language",
            sa.String(length=16),
            nullable=False,
            server_default="ko-KR",
        ),
    )
    op.create_table(
        "phone_approval_history",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("call_plan_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("decided_by", sa.String(length=120), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("phone_snapshot", sa.String(length=16), nullable=False),
        sa.Column("call_plan_snapshot", sa.JSON(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["call_plan_id"], ["phone_call_plans.id"]),
    )
    op.create_index(
        "ix_phone_approval_history_plan_decided",
        "phone_approval_history",
        ["call_plan_id", "decided_at", "id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_phone_approval_history_plan_decided",
        table_name="phone_approval_history",
    )
    op.drop_table("phone_approval_history")
    op.drop_column("phone_call_plans", "language")
