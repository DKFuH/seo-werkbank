"""Add optional, manually entered effort and dependency notes."""
import sqlalchemy as sa

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("seo_work_items", sa.Column("estimated_minutes", sa.Integer(), nullable=True))
    op.add_column("seo_work_items", sa.Column("dependency_notes", sa.Text(), nullable=True))


def downgrade():
    with op.batch_alter_table("seo_work_items") as batch:
        batch.drop_column("dependency_notes")
        batch.drop_column("estimated_minutes")
