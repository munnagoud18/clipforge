import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    TypeDecorator,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class StringList(TypeDecorator):
    """Stores list[str] as PostgreSQL ARRAY(String) in prod and JSON in SQLite local mode."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(ARRAY(String))
        return dialect.type_descriptor(JSON())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    google_id: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    plan: Mapped[str] = mapped_column(String(32), default="free", nullable=False)  # free | pro
    credits: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    monthly_videos_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    monthly_minutes_used: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    usage_reset_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    webhook_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    email_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    projects: Mapped[list["Project"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)

    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(String(32), default="url", nullable=False)  # url | upload
    source_s3_key: Mapped[str | None] = mapped_column(Text, nullable=True)

    title: Mapped[str] = mapped_column(String(500), default="Untitled Video", nullable=False)
    channel: Mapped[str | None] = mapped_column(String(255), nullable=True)
    duration: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    thumbnail: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(String(32), default="queued", index=True, nullable=False)
    current_stage: Mapped[str] = mapped_column(String(64), default="queued", nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    options: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    tos_accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    share_token: Mapped[str] = mapped_column(String(64), unique=True, index=True, default=lambda: uuid.uuid4().hex[:16])

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    user: Mapped["User"] = relationship(back_populates="projects")
    transcript: Mapped["Transcript | None"] = relationship(back_populates="project", uselist=False, cascade="all, delete-orphan")
    clips: Mapped[list["Clip"]] = relationship(back_populates="project", cascade="all, delete-orphan", order_by="Clip.score.desc()")
    jobs: Mapped[list["Job"]] = relationship(back_populates="project", cascade="all, delete-orphan", order_by="Job.created_at.asc()")


class Transcript(Base):
    __tablename__ = "transcripts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), unique=True, nullable=False)

    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    full_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # segments: [{id, start, end, text, speaker, words: [{word, start, end, probability}]}]
    segments: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    scene_cuts: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    audio_peaks: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    project: Mapped["Project"] = relationship(back_populates="transcript")


class Clip(Base):
    __tablename__ = "clips"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)

    start: Mapped[float] = mapped_column(Float, nullable=False)
    end: Mapped[float] = mapped_column(Float, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    hook: Mapped[str] = mapped_column(Text, default="", nullable=False)

    score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, default="", nullable=False)

    hashtags: Mapped[list[str]] = mapped_column(StringList(), default=list, nullable=False)
    suggested_caption: Mapped[str] = mapped_column(Text, default="", nullable=False)

    caption_style: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    caption_overrides: Mapped[list | None] = mapped_column(JSON, nullable=True)
    render_options: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    output_s3_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    preview_s3_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    project: Mapped["Project"] = relationship(back_populates="clips")


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)

    type: Mapped[str] = mapped_column(String(32), nullable=False)  # download | transcribe | analyze | render
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    logs: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    project: Mapped["Project"] = relationship(back_populates="jobs")


class TranscriptCache(Base):
    __tablename__ = "transcript_cache"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    url_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    normalized_url: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    duration: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    full_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    segments: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    scene_cuts: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    audio_peaks: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class DmcaNotice(Base):
    __tablename__ = "dmca_notices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    reporter_name: Mapped[str] = mapped_column(String(255), nullable=False)
    reporter_email: Mapped[str] = mapped_column(String(255), nullable=False)
    target_url: Mapped[str] = mapped_column(Text, nullable=False)
    project_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    work_description: Mapped[str] = mapped_column(Text, nullable=False)
    good_faith_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    signature: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="received", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    event_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
