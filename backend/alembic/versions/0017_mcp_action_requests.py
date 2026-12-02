"""Opt-in MCP permission for proposing project actions."""

import sqlalchemy as sa

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("mcp_tokens", sa.Column("allow_action_requests", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("mcp_tokens", sa.Column("action_grant_id", sa.String(32), nullable=True))


def downgrade():
    op.drop_column("mcp_tokens", "action_grant_id")
    op.drop_column("mcp_tokens", "allow_action_requests")
