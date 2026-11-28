from __future__ import annotations

from datetime import datetime
from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from database.models import Base


class MiniAppSet(Base):
    __tablename__ = "miniapp_sets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    genre: Mapped[str] = mapped_column(String(32), nullable=False)
    duration: Mapped[int] = mapped_column(Integer, nullable=False)
    bpm_bucket: Mapped[str | None] = mapped_column(String(32), nullable=True)
    tracks: Mapped[list] = mapped_column(JSON, nullable=False)
    total_duration_sec: Mapped[int] = mapped_column(Integer, nullable=False)
    actual_duration_sec: Mapped[int] = mapped_column(Integer, nullable=False)
    favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="ready", nullable=False)
    sent_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )


class MiniAppYouTubeJob(Base):
    __tablename__ = "miniapp_youtube_jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    url: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="running")
    progress: Mapped[str] = mapped_column(Text, nullable=False, default="Готовим анализ…")
    title: Mapped[str] = mapped_column(String(1000), nullable=False, default="DJ-сет с YouTube")
    report: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tracks: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MiniAppYouTubePartnerSearch(Base):
    __tablename__ = "miniapp_youtube_partner_searches"

    job_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    track_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    delivery_job_id: Mapped[str | None] = mapped_column(String(32), nullable=True)


class MiniAppSpotifyDeliveryJob(Base):
    __tablename__ = "miniapp_spotify_delivery_jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    tracks: Mapped[list] = mapped_column(JSON, nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    current_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sent_track_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    failed_track_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    errors: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    message_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[float] = mapped_column(Float, nullable=False, index=True)


class MiniAppMember(Base):
    __tablename__ = "miniapp_members"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    first_name: Mapped[str] = mapped_column(String(128), nullable=False)
    subscription_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MiniAppKnowledgeVideo(Base):
    __tablename__ = "miniapp_knowledge_videos"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    filename: Mapped[str] = mapped_column(String(80), nullable=False)
    media_type: Mapped[str] = mapped_column(String(40), nullable=False)
    uploaded_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
