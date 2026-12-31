"""Per-project business profile (places, brand, own business terms) for editorial weighting."""
import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("sites") as batch:
        batch.add_column(sa.Column("business_profile", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("sites") as batch:
        batch.drop_column("business_profile")
