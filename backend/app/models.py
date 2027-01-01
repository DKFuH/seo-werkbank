"""SQLAlchemy ORM models."""
from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, deferred, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def naive_utc(value: datetime) -> datetime:
    """Store user-supplied timestamps as naive UTC, converting any explicit offset first."""
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Site(Base):
    __tablename__ = "sites"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    url: Mapped[str] = mapped_column(String(2048))
    domain: Mapped[str] = mapped_column(String(255), index=True)
    gsc_property: Mapped[str | None] = mapped_column(String(512), nullable=True)
    crawl_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Editorial weighting terms (places, brand, own business terms); see services/business_value.py.
    business_profile: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=dict, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    crawls: Mapped[list[Crawl]] = relationship(back_populates="site", cascade="all, delete-orphan", passive_deletes=True)


class PageTypeOverride(Base):
    __tablename__ = "page_type_overrides"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(2048))
    page_type: Mapped[str] = mapped_column(String(30))
    __table_args__ = (UniqueConstraint("site_id", "url", name="uq_page_type_override_site_url"),)


class McpToken(Base):
    __tablename__ = "mcp_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    password_version: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    allow_action_requests: Mapped[bool] = mapped_column(Boolean, default=False)
    action_grant_id: Mapped[str | None] = mapped_column(String(32), nullable=True)


class Competitor(Base):
    __tablename__ = "competitors"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    url: Mapped[str] = mapped_column(String(2048))
    domain: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Crawl(Base):
    __tablename__ = "crawls"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    competitor_id: Mapped[int | None] = mapped_column(ForeignKey("competitors.id", ondelete="CASCADE"), nullable=True, index=True)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|running|completed|failed|cancelled
    start_url: Mapped[str] = mapped_column(String(2048))
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    stats: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    pages_crawled: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    site: Mapped[Site] = relationship(back_populates="crawls")


class UrlPortfolioRun(Base):
    """Immutable snapshot of one per-URL portfolio evaluation."""

    __tablename__ = "url_portfolio_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    crawl_id: Mapped[int] = mapped_column(ForeignKey("crawls.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    medians: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class UrlPortfolioRow(Base):
    """One stable URL result belonging to a :class:`UrlPortfolioRun`."""

    __tablename__ = "url_portfolio_rows"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("url_portfolio_runs.id", ondelete="CASCADE"), index=True)
    page_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    work_item_id: Mapped[int | None] = mapped_column(ForeignKey("seo_work_items.id", ondelete="SET NULL"), nullable=True)
    url: Mapped[str] = mapped_column(String(2048))
    directory: Mapped[str] = mapped_column(String(500), default="/")
    page_type: Mapped[str] = mapped_column(String(30), default="page")
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    indexable: Mapped[bool] = mapped_column(Boolean, default=False)
    age_bucket: Mapped[str] = mapped_column(String(30), default="evergreen_or_unknown")
    content_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    content_date_source: Mapped[str | None] = mapped_column(String(60), nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    inlinks: Mapped[int] = mapped_column(Integer, default=0)
    gsc_clicks: Mapped[float] = mapped_column(Float, default=0)
    gsc_impressions: Mapped[float] = mapped_column(Float, default=0)
    analytics_sessions: Mapped[float | None] = mapped_column(Float, nullable=True)
    backlinks_live: Mapped[int] = mapped_column(Integer, default=0)
    backlinks_unverified: Mapped[int] = mapped_column(Integer, default=0)
    interest: Mapped[str | None] = mapped_column(String(40), nullable=True)
    scores: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    todo_code: Mapped[str] = mapped_column(String(60))
    todo: Mapped[str] = mapped_column(String(500))
    todo_rule: Mapped[int] = mapped_column(Integer)
    data_complete: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        Index("ix_url_portfolio_rows_run_todo", "run_id", "todo_code"),
        Index("ix_url_portfolio_rows_run_directory", "run_id", "directory"),
    )


class CroRun(Base):
    """One browser-based CRO check of selected pages. Outlives the crawl it chose its pages from."""

    __tablename__ = "cro_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    crawl_id: Mapped[int | None] = mapped_column(ForeignKey("crawls.id", ondelete="SET NULL"), nullable=True)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CroPageResult(Base):
    """Measurements and findings for one page of a :class:`CroRun`; screenshots live under ``data_dir``."""

    __tablename__ = "cro_page_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("cro_runs.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(2048))
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    h1: Mapped[str | None] = mapped_column(Text, nullable=True)
    visits: Mapped[float | None] = mapped_column(Float, nullable=True)
    findings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    measurements: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    page_text: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class Page(Base):
    """One crawled URL (HTML page, redirect, asset or failed request)."""

    __tablename__ = "pages"
    id: Mapped[int] = mapped_column(primary_key=True)
    crawl_id: Mapped[int] = mapped_column(ForeignKey("crawls.id", ondelete="CASCADE"))
    url: Mapped[str] = mapped_column(String(2048))
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_html: Mapped[bool] = mapped_column(Boolean, default=False)
    redirect_to: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    depth: Mapped[int | None] = mapped_column(Integer, nullable=True)
    found_via: Mapped[str] = mapped_column(String(20), default="link")  # start|link|sitemap|redirect
    blocked_by_robots: Mapped[bool] = mapped_column(Boolean, default=False)
    in_sitemap: Mapped[bool] = mapped_column(Boolean, default=False)
    indexable: Mapped[bool] = mapped_column(Boolean, default=False)
    indexability_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    h1: Mapped[str | None] = mapped_column(Text, nullable=True)
    canonical: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    meta_robots: Mapped[str | None] = mapped_column(String(255), nullable=True)
    lang: Mapped[str | None] = mapped_column(String(35), nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    response_ms: Mapped[int] = mapped_column(Integer, default=0)
    content_hash: Mapped[str | None] = mapped_column(String(40), nullable=True)
    simhash: Mapped[str | None] = mapped_column(String(16), nullable=True)
    inlinks: Mapped[int] = mapped_column(Integer, default=0)
    outlinks: Mapped[int] = mapped_column(Integer, default=0)
    external_outlinks: Mapped[int] = mapped_column(Integer, default=0)
    pagerank: Mapped[float] = mapped_column(Float, default=0.0)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    issue_count: Mapped[int] = mapped_column(Integer, default=0)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # headings, images, og, schema, hreflang ...
    text: Mapped[str | None] = deferred(mapped_column(Text, nullable=True))  # extracted body text (truncated)

    __table_args__ = (
        Index("ix_pages_crawl_url", "crawl_id", "url"),
        Index("ix_pages_crawl_status", "crawl_id", "status_code"),
    )


class Link(Base):
    __tablename__ = "links"
    id: Mapped[int] = mapped_column(primary_key=True)
    crawl_id: Mapped[int] = mapped_column(ForeignKey("crawls.id", ondelete="CASCADE"))
    source_page_id: Mapped[int] = mapped_column(Integer, index=True)
    source_url: Mapped[str] = mapped_column(String(2048))
    target_url: Mapped[str] = mapped_column(String(2048))
    anchor: Mapped[str | None] = mapped_column(String(500), nullable=True)
    kind: Mapped[str] = mapped_column(String(12), default="a")  # a|img
    nofollow: Mapped[bool] = mapped_column(Boolean, default=False)
    is_internal: Mapped[bool] = mapped_column(Boolean, default=True)
    placements: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    target_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_error: Mapped[str | None] = mapped_column(String(300), nullable=True)

    __table_args__ = (
        Index("ix_links_crawl_target", "crawl_id", "target_url"),
        Index("ix_links_crawl_internal", "crawl_id", "is_internal"),
    )


class Issue(Base):
    __tablename__ = "issues"
    id: Mapped[int] = mapped_column(primary_key=True)
    crawl_id: Mapped[int] = mapped_column(ForeignKey("crawls.id", ondelete="CASCADE"))
    page_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    url: Mapped[str] = mapped_column(String(2048))
    rule_id: Mapped[str] = mapped_column(String(60))
    severity: Mapped[str] = mapped_column(String(10))
    category: Mapped[str] = mapped_column(String(30))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    __table_args__ = (Index("ix_issues_crawl_rule", "crawl_id", "rule_id"),)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    site_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Keyword(Base):
    __tablename__ = "keywords"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    keyword: Mapped[str] = mapped_column(String(500))
    source: Mapped[str] = mapped_column(String(40), default="manual")
    intent: Mapped[str | None] = mapped_column(String(20), nullable=True)
    cluster: Mapped[str | None] = mapped_column(String(255), nullable=True)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Keyword portfolio (GSC rank tracking): only tracked keywords appear in the portfolio dashboard.
    tracked: Mapped[bool] = mapped_column(Boolean, default=False)
    label: Mapped[str | None] = mapped_column(String(40), nullable=True)
    target_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    measurement: Mapped[str] = mapped_column(String(20), default="national")  # national|lokal|marke
    priority: Mapped[int] = mapped_column(Integer, default=2)  # 1 (high) .. 3
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (Index("ix_keywords_site_kw", "site_id", "keyword", unique=True),)


class GscRow(Base):
    """Search Console performance data. ``dataset`` tells which dimensions are populated."""

    __tablename__ = "gsc_rows"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"))
    dataset: Mapped[str] = mapped_column(String(20))  # query_page|country|device|appearance
    day: Mapped[date | None] = mapped_column(Date, nullable=True)
    query: Mapped[str | None] = mapped_column(String(700), nullable=True)
    page: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    country: Mapped[str | None] = mapped_column(String(8), nullable=True)
    device: Mapped[str | None] = mapped_column(String(12), nullable=True)
    appearance: Mapped[str | None] = mapped_column(String(60), nullable=True)
    clicks: Mapped[float] = mapped_column(Float, default=0)
    impressions: Mapped[float] = mapped_column(Float, default=0)
    position: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(10), default="api")  # api|csv

    __table_args__ = (Index("ix_gsc_site_ds_day", "site_id", "dataset", "day"),)


class Backlink(Base):
    __tablename__ = "backlinks"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    source_url: Mapped[str] = mapped_column(String(2048))
    source_domain: Mapped[str] = mapped_column(String(255), index=True)
    target_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    anchor: Mapped[str | None] = mapped_column(String(500), nullable=True)
    nofollow: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    origin: Mapped[str] = mapped_column(String(30), default="import")  # which dataset supplied the row
    status: Mapped[str] = mapped_column(String(20), default="unverified")  # unverified|live|lost|source_error
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_checked: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    assessment: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Monitor(Base):
    __tablename__ = "monitors"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # uptime|audit|sitemap|metadata|competitor|gsc
    name: Mapped[str] = mapped_column(String(255))
    interval_hours: Mapped[float] = mapped_column(Float, default=24)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    next_run: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    monitor_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    severity: Mapped[str] = mapped_column(String(10), default="medium")
    title: Mapped[str] = mapped_column(String(300))
    message: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class PageSpeedResult(Base):
    __tablename__ = "pagespeed_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), nullable=True, index=True)
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    url: Mapped[str] = mapped_column(String(2048))
    strategy: Mapped[str] = mapped_column(String(10))
    source: Mapped[str] = mapped_column(String(20))  # psi_api|local_lighthouse
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Citation(Base):
    """Local-SEO citation (business listing) imported by the user."""

    __tablename__ = "citations"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(255))
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(60), nullable=True)


class Setting(Base):
    """Instance-wide key/value settings (integration credentials, provider choices)."""

    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class SeoWorkItem(Base):
    """A manually maintained, site-scoped editorial/SEO workflow record."""

    __tablename__ = "seo_work_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(24))
    title: Mapped[str] = mapped_column(String(300))
    target_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    evidence_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[int] = mapped_column(Integer, default=3)  # 1 immediate .. 4 observe
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    priority_reason: Mapped[str] = mapped_column(Text, default="")
    estimated_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dependency_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    origin: Mapped[str | None] = mapped_column(String(40), nullable=True)
    origin_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    origin_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    __table_args__ = (Index("ix_seo_work_items_site_kind", "site_id", "kind"),)


class PriorityDecision(Base):
    """A user's decision about one material version of a priority candidate."""

    __tablename__ = "priority_decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    candidate_id: Mapped[str] = mapped_column(String(64))
    candidate_key: Mapped[str] = mapped_column(String(255))
    fingerprint: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20))  # accepted|snoozed|dismissed
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reason: Mapped[str] = mapped_column(String(500), default="")
    work_item_id: Mapped[int | None] = mapped_column(ForeignKey("seo_work_items.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("site_id", "candidate_id", "fingerprint", name="uq_priority_decision_candidate_version"),
        Index("ix_priority_decisions_site_state", "site_id", "state"),
    )


class SeoPerformanceSnapshot(Base):
    """Actual dated GSC metrics saved for *manual* before/after review, not causal attribution."""

    __tablename__ = "seo_performance_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    work_item_id: Mapped[int] = mapped_column(ForeignKey("seo_work_items.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(20))  # baseline|followup
    source: Mapped[str] = mapped_column(String(10))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    clicks: Mapped[float] = mapped_column(Float)
    impressions: Mapped[float] = mapped_column(Float)
    position: Mapped[float | None] = mapped_column(Float, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AiVisibilityObservation(Base):
    """Manually supplied AI response observation; not a provider integration or live ranking."""

    __tablename__ = "ai_visibility_observations"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(30))
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt: Mapped[str] = mapped_column(Text)
    brand_mentioned: Mapped[bool] = mapped_column(Boolean, default=False)
    cited_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    evidence_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    response_excerpt: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    observed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (Index("ix_ai_visibility_site_platform_date", "site_id", "platform", "observed_at"),)


class SeoContentProposal(Base):
    """Reviewable user-authored content revision, never automatically published."""

    __tablename__ = "seo_content_proposals"
    id: Mapped[int] = mapped_column(primary_key=True)
    work_item_id: Mapped[int] = mapped_column(ForeignKey("seo_work_items.id", ondelete="CASCADE"), unique=True, index=True)
    original_text: Mapped[str] = mapped_column(Text, default="")
    proposed_text: Mapped[str] = mapped_column(Text)
    rationale: Mapped[str] = mapped_column(Text, default="")
    content_type: Mapped[str] = mapped_column(String(40), default="text/plain")
    status: Mapped[str] = mapped_column(String(20), default="draft")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    marked_published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class RankTarget(Base):
    """An explicit keyword, search engine, locale and intended landing page."""

    __tablename__ = "rank_targets"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    keyword: Mapped[str] = mapped_column(String(500))
    engine: Mapped[str] = mapped_column(String(24), default="google")
    country: Mapped[str] = mapped_column(String(2), default="de")
    language: Mapped[str] = mapped_column(String(2), default="de")
    device: Mapped[str] = mapped_column(String(12), default="desktop")
    location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    landing_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (Index("ix_rank_targets_site_keyword", "site_id", "keyword"),)


class RankObservation(Base):
    """A provider-sourced or manually supplied observation, NOT a GSC average."""

    __tablename__ = "rank_observations"
    id: Mapped[int] = mapped_column(primary_key=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("rank_targets.id", ondelete="CASCADE"), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    provider: Mapped[str] = mapped_column(String(32))
    position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    result_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    search_depth: Mapped[int] = mapped_column(Integer, default=10)
    serp_features: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(String(1000), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SeoResearchRecord(Base):
    """Site-scoped, manually reviewed SEO research evidence or planning entry."""

    __tablename__ = "seo_research_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(300))
    source: Mapped[str] = mapped_column(String(32), default="manual")
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")
    observed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    __table_args__ = (Index("ix_seo_research_site_kind", "site_id", "kind"),)


class AiPromptTest(Base):
    """An explicit prompt test. Responses are sampled, not verified web-search results."""

    __tablename__ = "ai_prompt_tests"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    prompt: Mapped[str] = mapped_column(Text)
    brand_terms: Mapped[list] = mapped_column(JSON, default=list)
    competitor_terms: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AiPromptSample(Base):
    """Human-recorded or explicitly requested provider-model answer."""

    __tablename__ = "ai_prompt_samples"
    id: Mapped[int] = mapped_column(primary_key=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("ai_prompt_tests.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(32))
    provider: Mapped[str] = mapped_column(String(32))
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    answer: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class UptimeCheck(Base):
    """One uptime probe of one URL: outcome, total response time, HTTP status. Kept for 90 days."""

    __tablename__ = "uptime_checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id: Mapped[int] = mapped_column(ForeignKey("monitors.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(2048))
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    outcome: Mapped[str] = mapped_column(String(20))  # ok|slow|timeout|ssl|dns|connection|redirect|not_found|server_error|http_error|encoding|incomplete|too_large
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    __table_args__ = (Index("ix_uptime_checks_monitor_time", "monitor_id", "checked_at"),)


class UptimeIncident(Base):
    """A period in which a URL was down or slow, from the first failing to the first good check."""

    __tablename__ = "uptime_incidents"
    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id: Mapped[int] = mapped_column(ForeignKey("monitors.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(2048))
    outcome: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(String(300))
    started_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    checks: Mapped[int] = mapped_column(Integer, default=1)


class KeywordNote(Base):
    """Change journal entry for a tracked keyword ("title and intro rewritten"), shown in its position chart."""

    __tablename__ = "keyword_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    keyword_id: Mapped[int] = mapped_column(ForeignKey("keywords.id", ondelete="CASCADE"), index=True)
    event_date: Mapped[date] = mapped_column(Date)
    title: Mapped[str] = mapped_column(String(160))
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RedirectRule(Base):
    """Site-scoped redirect proposal; exports never change external servers."""
    __tablename__ = "redirect_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    source_url: Mapped[str] = mapped_column(String(2048))
    target_url: Mapped[str] = mapped_column(String(2048))
    status_code: Mapped[int] = mapped_column(Integer, default=301)
    origin: Mapped[str] = mapped_column(String(20), default="manual")
    state: Mapped[str] = mapped_column(String(20), default="proposed")
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    __table_args__ = (Index("ix_redirect_rules_site_state", "site_id", "state"),
                      Index("ux_redirect_rules_site_source", "site_id", "source_url", unique=True))


class LogImport(Base):
    """Metadata only. Raw server logs and IP addresses are never stored."""
    __tablename__ = "log_imports"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    format: Mapped[str] = mapped_column(String(24))
    state: Mapped[str] = mapped_column(String(20), default="processing")
    lines_total: Mapped[int] = mapped_column(Integer, default=0)
    lines_parsed: Mapped[int] = mapped_column(Integer, default=0)
    lines_skipped: Mapped[int] = mapped_column(Integer, default=0)
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class LogAggregate(Base):
    __tablename__ = "log_aggregates"
    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("log_imports.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    path: Mapped[str] = mapped_column(String(2048))
    status: Mapped[int] = mapped_column(Integer)
    agent_class: Mapped[str] = mapped_column(String(30))
    count: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (Index("ix_log_aggregate_day", "import_id", "day"),)


class Log404(Base):
    __tablename__ = "log_404"
    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("log_imports.id", ondelete="CASCADE"), index=True)
    path: Mapped[str] = mapped_column(String(2048))
    referrer_host: Mapped[str] = mapped_column(String(255), default="")
    agent_class: Mapped[str] = mapped_column(String(30))
    count: Mapped[int] = mapped_column(Integer, default=0)
    first_seen: Mapped[datetime] = mapped_column(DateTime)
    last_seen: Mapped[datetime] = mapped_column(DateTime)


class SchemaTemplate(Base):
    """Site-scoped JSON-LD mapping template; applies only to previews."""
    __tablename__ = "schema_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    schema_type: Mapped[str] = mapped_column(String(80))
    url_pattern: Mapped[str] = mapped_column(String(300), default="*")
    field_mapping: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class ReportSnapshot(Base):
    """Immutable per-site report payload captured from a completed crawl and stored metrics."""
    __tablename__ = "report_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    origin: Mapped[str] = mapped_column(String(24), default="manual")
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SearchProviderSnapshot(Base):
    """Immutable provider evidence, never a merged Google/Bing metric."""
    __tablename__ = "search_provider_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(24))
    operation: Mapped[str] = mapped_column(String(40))
    property_url: Mapped[str] = mapped_column(String(2048))
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SearchProviderRow(Base):
    """Normalized provider metrics per period exactly as reported (Bing weeks stay weeks).

    One row per site, provider, dimension, granularity, key and period start; re-imports update it in place.
    Missing provider values stay NULL and are never read as zero. Google data remains in ``gsc_rows``.
    """
    __tablename__ = "search_provider_rows"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(24))
    dimension: Mapped[str] = mapped_column(String(10))  # total|query|page
    granularity: Mapped[str] = mapped_column(String(10))  # day|week
    key: Mapped[str] = mapped_column(String(2048), default="")
    key_hash: Mapped[str] = mapped_column(String(64))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    clicks: Mapped[float | None] = mapped_column(Float, nullable=True)
    impressions: Mapped[float | None] = mapped_column(Float, nullable=True)
    position: Mapped[float | None] = mapped_column(Float, nullable=True)
    snapshot_id: Mapped[int | None] = mapped_column(ForeignKey("search_provider_snapshots.id", ondelete="SET NULL"), nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (
        UniqueConstraint("site_id", "provider", "dimension", "granularity", "key_hash", "period_start",
                         name="uq_search_provider_rows_period"),
        Index("ix_search_provider_rows_lookup", "site_id", "provider", "dimension", "period_start"),
    )


class QueryIntent(Base):
    """Site-isolated, provider-specific intent observations (including manual override)."""
    __tablename__ = "query_intents"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    query_key: Mapped[str] = mapped_column(String(700))
    query_hash: Mapped[str] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(24))
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (
        UniqueConstraint("site_id", "query_hash", "provider", name="uq_query_intent_site_provider"),
    )
