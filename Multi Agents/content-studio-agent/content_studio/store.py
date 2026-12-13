"""Run store. SQLite locally, Postgres (Supabase) when DATABASE_URL is set."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text, create_engine, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from .config import get_settings


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


class Base(DeclarativeBase):
    pass


class RunRow(Base):
    __tablename__ = "cs_runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    topic: Mapped[str] = mapped_column(Text)
    angle: Mapped[str] = mapped_column(Text, default="")
    domain: Mapped[str] = mapped_column(String(32), default="civic")
    source_urls: Mapped[list] = mapped_column(JSON, default=list)
    state: Mapped[str] = mapped_column(String(32))
    harness_version: Mapped[str] = mapped_column(String(32), default="")
    sources: Mapped[list] = mapped_column(JSON, default=list)
    brief: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    draft: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    edited: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    guardrails: Mapped[list] = mapped_column(JSON, default=list)
    acks: Mapped[list] = mapped_column(JSON, default=list)
    decision: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    rework: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    rework_count: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    seconds: Mapped[float] = mapped_column(Float, default=0.0)
    trace_id: Mapped[str] = mapped_column(String(64), default="")
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mock: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class SpanRow(Base):
    __tablename__ = "cs_spans"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(32), index=True)
    agent: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64), default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    seconds: Mapped[float] = mapped_column(Float, default=0.0)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    harness_files: Mapped[list] = mapped_column(JSON, default=list)
    summary: Mapped[str] = mapped_column(Text, default="")
    guardrails: Mapped[list] = mapped_column(JSON, default=list)


class FailureRow(Base):
    __tablename__ = "cs_failures"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))  # rework, kill, eval_fail, guardrail
    run_id: Mapped[str] = mapped_column(String(32), default="")
    story_id: Mapped[str] = mapped_column(String(64), default="")  # eval story id, if any
    title: Mapped[str] = mapped_column(Text)
    domain: Mapped[str] = mapped_column(String(32), default="civic")
    agent: Mapped[str] = mapped_column(String(32), default="")
    evidence: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="new")  # new, ready, adopted, rejected, dismissed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ProposalRow(Base):
    __tablename__ = "cs_proposals"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    failure_id: Mapped[str] = mapped_column(String(32), index=True)
    base_version: Mapped[str] = mapped_column(String(32), default="")
    candidates: Mapped[list] = mapped_column(JSON, default=list)
    composition: Mapped[dict] = mapped_column(JSON, default=dict)
    diffs: Mapped[list] = mapped_column(JSON, default=list)
    output_a: Mapped[str] = mapped_column(Text, default="")
    output_b: Mapped[str] = mapped_column(Text, default="")
    b_is_proposed: Mapped[bool] = mapped_column(Boolean, default=True)
    improver_pick: Mapped[str] = mapped_column(String(1), default="")
    improver_why: Mapped[str] = mapped_column(Text, default="")
    owner_pick: Mapped[str] = mapped_column(String(1), default="")
    metrics: Mapped[list] = mapped_column(JSON, default=list)
    ledger: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="ready")
    pr_url: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class HarnessVersionRow(Base):
    """An adopted or manual edit to one harness file. The newest active row wins over the repo file."""

    __tablename__ = "cs_harness_files"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    path: Mapped[str] = mapped_column(String(200), index=True)
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(32))  # manual, improve, revert
    note: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LessonRow(Base):
    __tablename__ = "cs_lessons"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    domain: Mapped[str] = mapped_column(String(32), index=True)
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text, default="")
    retired: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class EvalRunRow(Base):
    __tablename__ = "cs_eval_runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    harness_version: Mapped[str] = mapped_column(String(32), index=True)
    results: Mapped[list] = mapped_column(JSON, default=list)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    mock: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


TABLES = [t.__tablename__ for t in (RunRow, SpanRow, FailureRow, ProposalRow, HarnessVersionRow, LessonRow, EvalRunRow)]


@lru_cache(maxsize=4)
def _engine(url: str):
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    kwargs = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(url, **kwargs)
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        # Supabase exposes the public schema through its Data API. Row level
        # security with no policies keeps these tables private to the app's
        # own database connection.
        with engine.begin() as conn:
            for t in TABLES:
                conn.execute(text(f'ALTER TABLE "{t}" ENABLE ROW LEVEL SECURITY'))
    return engine


def session(url: str | None = None) -> Session:
    url = url or get_settings().database_url
    return sessionmaker(bind=_engine(url), expire_on_commit=False)()


__all__ = [
    "Base", "RunRow", "SpanRow", "FailureRow", "ProposalRow", "HarnessVersionRow", "LessonRow",
    "EvalRunRow", "session", "new_id", "now", "select",
]
