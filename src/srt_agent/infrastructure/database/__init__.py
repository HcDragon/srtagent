"""Database layer — SQLAlchemy ORM model and job repository."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    create_engine,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from srt_agent.core.models.job import ProcessingJob
from srt_agent.enums import JobStatus
from srt_agent.infrastructure.logging import get_logger

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine

log = get_logger(__name__)


# ── ORM model ─────────────────────────────────────────────────────────────────

class Base(DeclarativeBase):
    pass


class JobRecord(Base):
    __tablename__ = "jobs"

    id               = Column(String(32), primary_key=True)
    video_path       = Column(Text,    nullable=False)
    output_dir       = Column(Text,    nullable=False)
    status           = Column(String(32), nullable=False, default=JobStatus.PENDING.value)
    error_code       = Column(String(8),  nullable=True)
    error_message    = Column(Text,    nullable=True)
    detected_language       = Column(String(16), nullable=True)
    transcription_confidence= Column(Float,  nullable=True)
    output_files     = Column(Text,    nullable=True)   # JSON list of paths
    retry_count      = Column(Integer, nullable=False, default=0)
    whisper_model    = Column(String(32), nullable=True)
    enable_enhancement = Column(Boolean, nullable=False, default=True)
    created_at       = Column(DateTime(timezone=True), nullable=False)
    started_at       = Column(DateTime(timezone=True), nullable=True)
    completed_at     = Column(DateTime(timezone=True), nullable=True)


# ── Repository ────────────────────────────────────────────────────────────────

class JobRepository:
    """
    Persists and retrieves :class:`ProcessingJob` records.

    Args:
        db_path: Path to the SQLite database file.
    """

    def __init__(self, db_path: Path) -> None:
        self._engine: Engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(self._engine)
        self._Session = sessionmaker(self._engine)
        log.debug("JobRepository initialised: %s", db_path)

    # ── Write ─────────────────────────────────────────────────────────────────

    def save(self, job: ProcessingJob) -> None:
        """Insert or update a job record."""
        with self._Session() as session:
            existing = session.get(JobRecord, job.id.hex)
            if existing:
                _update_record(existing, job)
            else:
                session.add(_to_record(job))
            session.commit()

    # ── Read ──────────────────────────────────────────────────────────────────

    def get(self, job_id: UUID) -> ProcessingJob | None:
        """Return the job for *job_id*, or None if not found."""
        with self._Session() as session:
            rec = session.get(JobRecord, job_id.hex)
            return _to_job(rec) if rec else None

    def all(self, *, limit: int = 200) -> list[ProcessingJob]:
        """Return the most recent *limit* jobs ordered newest-first."""
        with self._Session() as session:
            rows = session.execute(
                select(JobRecord)
                .order_by(JobRecord.created_at.desc())
                .limit(limit)
            ).scalars().all()
            return [_to_job(r) for r in rows]

    def by_status(self, status: JobStatus) -> list[ProcessingJob]:
        """Return all jobs with the given status."""
        with self._Session() as session:
            rows = session.execute(
                select(JobRecord).where(JobRecord.status == status.value)
            ).scalars().all()
            return [_to_job(r) for r in rows]

    def delete(self, job_id: UUID) -> bool:
        """Delete a record. Returns True if it existed."""
        with self._Session() as session:
            rec = session.get(JobRecord, job_id.hex)
            if rec is None:
                return False
            session.delete(rec)
            session.commit()
            return True

    def count(self) -> int:
        with self._Session() as session:
            return session.query(JobRecord).count()


# ── Conversion helpers ────────────────────────────────────────────────────────

def _to_record(job: ProcessingJob) -> JobRecord:
    rec = JobRecord()
    _update_record(rec, job)
    rec.id = job.id.hex
    rec.created_at = job.created_at
    return rec


def _update_record(rec: JobRecord, job: ProcessingJob) -> None:
    rec.video_path              = str(job.video_path)
    rec.output_dir              = str(job.output_dir)
    rec.status                  = job.status.value
    rec.error_code              = job.error_code
    rec.error_message           = job.error_message
    rec.detected_language       = job.detected_language
    rec.transcription_confidence= job.transcription_confidence
    rec.output_files            = json.dumps([str(p) for p in job.output_files])
    rec.retry_count             = job.retry_count
    rec.whisper_model           = job.whisper_model
    rec.enable_enhancement      = job.enable_enhancement
    rec.started_at              = job.started_at
    rec.completed_at            = job.completed_at


def _to_job(rec: JobRecord) -> ProcessingJob:
    output_files: list[Path] = []
    if rec.output_files:
        try:
            output_files = [Path(p) for p in json.loads(rec.output_files)]
        except (json.JSONDecodeError, TypeError):
            pass

    job = ProcessingJob(
        video_path=Path(rec.video_path),
        output_dir=Path(rec.output_dir),
        status=JobStatus(rec.status),
        error_code=rec.error_code,
        error_message=rec.error_message,
        detected_language=rec.detected_language,
        transcription_confidence=rec.transcription_confidence,
        output_files=output_files,
        retry_count=rec.retry_count,
        whisper_model=rec.whisper_model,
        enable_enhancement=rec.enable_enhancement,
        created_at=rec.created_at or datetime.now(timezone.utc),
        started_at=rec.started_at,
        completed_at=rec.completed_at,
    )
    # Restore the original UUID
    object.__setattr__(job, "id", UUID(rec.id))
    return job
