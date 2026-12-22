"""Priority Center decisions and work-item urgency metadata."""
import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("seo_work_items", sa.Column("priority", sa.Integer(), nullable=False, server_default="3"))
    op.add_column("seo_work_items", sa.Column("due_date", sa.Date(), nullable=True))
    op.add_column("seo_work_items", sa.Column("priority_reason", sa.Text(), nullable=False, server_default=""))
    op.add_column("seo_work_items", sa.Column("origin", sa.String(length=40), nullable=True))
    op.add_column("seo_work_items", sa.Column("origin_key", sa.String(length=255), nullable=True))
    op.add_column("seo_work_items", sa.Column("origin_fingerprint", sa.String(length=64), nullable=True))
    op.create_table(
        "priority_decisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("site_id", sa.Integer(), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_id", sa.String(length=64), nullable=False),
        sa.Column("candidate_key", sa.String(length=255), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("snoozed_until", sa.DateTime(), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("work_item_id", sa.Integer(), sa.ForeignKey("seo_work_items.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("site_id", "candidate_id", "fingerprint", name="uq_priority_decision_candidate_version"),
    )
    op.create_index("ix_priority_decisions_site_id", "priority_decisions", ["site_id"])
    op.create_index("ix_priority_decisions_site_state", "priority_decisions", ["site_id", "state"])


def downgrade():
    op.drop_table("priority_decisions")
    op.drop_column("seo_work_items", "origin_fingerprint")
    op.drop_column("seo_work_items", "origin_key")
    op.drop_column("seo_work_items", "origin")
    op.drop_column("seo_work_items", "priority_reason")
    op.drop_column("seo_work_items", "due_date")
    op.drop_column("seo_work_items", "priority")
