from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class VideoTask(Base):
    """Fila persistente de una generacion de video (sustituye al store de filesystem
    de image-mcp: ver seccion 1.2 de docs/VIDEO_TEAM_PLAN.md).

    `source_image_path`, `last_image_path` y `source_image_public_url` solo los
    usan F-020/F-021 (i2v y first+last); se crean ya en F-018 para que esas
    features no necesiten una migracion nueva.
    """

    __tablename__ = "video_tasks"

    task_id: Mapped[str] = mapped_column(Text, primary_key=True)
    mode: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="queued")
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    negative_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    params: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    normalization_notes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    native: Mapped[dict | None] = mapped_column(JSON, nullable=False, default=dict)
    cost_estimate: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    cost_actual: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_image_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_image_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_image_public_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    video_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider_video_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    poll_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at_hint: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
