"""Store backlink observations and editorial assessments."""

import sqlalchemy as sa

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("backlinks", sa.Column("evidence", sa.JSON(), nullable=True))
    op.add_column("backlinks", sa.Column("assessment", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("backlinks") as batch:
        batch.drop_column("assessment")
        batch.drop_column("evidence")
