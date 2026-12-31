"""Normalized, idempotent search provider history (Bing rows per reported period)."""
import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "search_provider_rows",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("site_id", sa.Integer(), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("dimension", sa.String(10), nullable=False),
        sa.Column("granularity", sa.String(10), nullable=False),
        sa.Column("key", sa.String(2048), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("clicks", sa.Float(), nullable=True),
        sa.Column("impressions", sa.Float(), nullable=True),
        sa.Column("position", sa.Float(), nullable=True),
        sa.Column("snapshot_id", sa.Integer(), sa.ForeignKey("search_provider_snapshots.id", ondelete="SET NULL"), nullable=True),
        sa.Column("imported_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("site_id", "provider", "dimension", "granularity", "key_hash", "period_start",
                            name="uq_search_provider_rows_period"),
    )
    op.create_index("ix_search_provider_rows_lookup", "search_provider_rows", ["site_id", "provider", "dimension", "period_start"])


def downgrade():
    op.drop_index("ix_search_provider_rows_lookup", table_name="search_provider_rows")
    op.drop_table("search_provider_rows")
