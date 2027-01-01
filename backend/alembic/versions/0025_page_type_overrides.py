"""Store project-specific editorial page types."""
import sqlalchemy as sa

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "page_type_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("site_id", sa.Integer(), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("page_type", sa.String(30), nullable=False),
        sa.UniqueConstraint("site_id", "url", name="uq_page_type_override_site_url"),
    )
    op.create_index("ix_page_type_overrides_site_id", "page_type_overrides", ["site_id"])


def downgrade():
    op.drop_table("page_type_overrides")
