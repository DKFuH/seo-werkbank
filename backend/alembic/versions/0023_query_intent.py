"""Store site-scoped intent evidence separately by provider."""
import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "query_intents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("site_id", sa.Integer(), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("query_key", sa.String(700), nullable=False),
        sa.Column("query_hash", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("site_id", "query_hash", "provider", name="uq_query_intent_site_provider"),
    )
    op.create_index("ix_query_intents_site_id", "query_intents", ["site_id"])


def downgrade():
    op.drop_index("ix_query_intents_site_id", table_name="query_intents")
    op.drop_table("query_intents")
