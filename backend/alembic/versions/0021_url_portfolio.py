"""Persisted per-URL portfolio audit runs and rows."""
import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "url_portfolio_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("site_id", sa.Integer(), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("crawl_id", sa.Integer(), sa.ForeignKey("crawls.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("medians", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_url_portfolio_runs_site_id", "url_portfolio_runs", ["site_id"])
    op.create_index("ix_url_portfolio_runs_crawl_id", "url_portfolio_runs", ["crawl_id"])
    op.create_table(
        "url_portfolio_rows",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("url_portfolio_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_id", sa.Integer(), nullable=True),
        sa.Column("work_item_id", sa.Integer(), sa.ForeignKey("seo_work_items.id", ondelete="SET NULL"), nullable=True),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("directory", sa.String(length=500), nullable=False),
        sa.Column("page_type", sa.String(length=30), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("indexable", sa.Boolean(), nullable=False),
        sa.Column("age_bucket", sa.String(length=30), nullable=False),
        sa.Column("content_date", sa.String(length=10), nullable=True),
        sa.Column("content_date_source", sa.String(length=60), nullable=True),
        sa.Column("word_count", sa.Integer(), nullable=False),
        sa.Column("inlinks", sa.Integer(), nullable=False),
        sa.Column("gsc_clicks", sa.Float(), nullable=False),
        sa.Column("gsc_impressions", sa.Float(), nullable=False),
        sa.Column("analytics_sessions", sa.Float(), nullable=True),
        sa.Column("backlinks_live", sa.Integer(), nullable=False),
        sa.Column("backlinks_unverified", sa.Integer(), nullable=False),
        sa.Column("interest", sa.String(length=40), nullable=True),
        sa.Column("scores", sa.JSON(), nullable=False),
        sa.Column("todo_code", sa.String(length=60), nullable=False),
        sa.Column("todo", sa.String(length=500), nullable=False),
        sa.Column("todo_rule", sa.Integer(), nullable=False),
        sa.Column("data_complete", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_url_portfolio_rows_run_id", "url_portfolio_rows", ["run_id"])
    op.create_index("ix_url_portfolio_rows_run_todo", "url_portfolio_rows", ["run_id", "todo_code"])
    op.create_index("ix_url_portfolio_rows_run_directory", "url_portfolio_rows", ["run_id", "directory"])


def downgrade():
    op.drop_table("url_portfolio_rows")
    op.drop_table("url_portfolio_runs")
