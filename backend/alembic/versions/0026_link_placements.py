"""Record observed link placement without changing the crawl graph."""
import sqlalchemy as sa

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("links", sa.Column("placements", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("links") as batch:
        batch.drop_column("placements")
