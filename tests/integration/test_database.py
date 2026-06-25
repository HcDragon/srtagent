"""Integration tests for the database layer (JobRepository)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from srt_agent.core.models.job import ProcessingJob
from srt_agent.enums import JobStatus
from srt_agent.infrastructure.database import JobRepository


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture()
def repo(tmp_path: Path) -> JobRepository:
    return JobRepository(tmp_path / "test.db")


def _job(tmp_path: Path, **kwargs: object) -> ProcessingJob:
    p = tmp_path / "video.mp4"
    p.touch()
    return ProcessingJob(
        video_path=p,
        output_dir=tmp_path / "out",
        **kwargs,  # type: ignore[arg-type]
    )


# ── save / get ────────────────────────────────────────────────────────────────

class TestSaveAndGet:
    def test_save_and_retrieve(self, repo: JobRepository, tmp_path: Path) -> None:
        job = _job(tmp_path)
        repo.save(job)
        restored = repo.get(job.id)
        assert restored is not None
        assert restored.id == job.id

    def test_get_missing_returns_none(self, repo: JobRepository) -> None:
        assert repo.get(uuid4()) is None

    def test_video_path_preserved(self, repo: JobRepository, tmp_path: Path) -> None:
        job = _job(tmp_path)
        repo.save(job)
        assert repo.get(job.id).video_path == job.video_path  # type: ignore[union-attr]

    def test_status_preserved(self, repo: JobRepository, tmp_path: Path) -> None:
        job = _job(tmp_path)
        job.mark_failed("E001", "FFmpeg missing")
        repo.save(job)
        assert repo.get(job.id).status == JobStatus.FAILED  # type: ignore[union-attr]

    def test_update_on_second_save(self, repo: JobRepository, tmp_path: Path) -> None:
        job = _job(tmp_path)
        repo.save(job)
        job.mark_completed([tmp_path / "out.srt"])
        repo.save(job)
        restored = repo.get(job.id)
        assert restored is not None
        assert restored.status == JobStatus.COMPLETED

    def test_output_files_roundtrip(self, repo: JobRepository, tmp_path: Path) -> None:
        job = _job(tmp_path)
        job.mark_completed([tmp_path / "a.srt", tmp_path / "a.vtt"])
        repo.save(job)
        restored = repo.get(job.id)
        assert restored is not None
        assert len(restored.output_files) == 2

    def test_error_message_preserved(self, repo: JobRepository, tmp_path: Path) -> None:
        job = _job(tmp_path)
        job.mark_failed("E002", "extraction failed")
        repo.save(job)
        restored = repo.get(job.id)
        assert restored is not None
        assert restored.error_message == "extraction failed"

    def test_timestamps_preserved(self, repo: JobRepository, tmp_path: Path) -> None:
        job = _job(tmp_path)
        job.mark_started()
        repo.save(job)
        restored = repo.get(job.id)
        assert restored is not None
        assert restored.started_at is not None

    def test_detected_language_preserved(self, repo: JobRepository, tmp_path: Path) -> None:
        job = _job(tmp_path)
        job.detected_language = "ja"
        repo.save(job)
        assert repo.get(job.id).detected_language == "ja"  # type: ignore[union-attr]

    def test_enable_enhancement_false(self, repo: JobRepository, tmp_path: Path) -> None:
        job = _job(tmp_path, enable_enhancement=False)
        repo.save(job)
        assert repo.get(job.id).enable_enhancement is False  # type: ignore[union-attr]


# ── all / by_status / count ───────────────────────────────────────────────────

class TestQuery:
    def test_all_returns_saved_jobs(self, repo: JobRepository, tmp_path: Path) -> None:
        for _ in range(3):
            repo.save(_job(tmp_path))
        assert len(repo.all()) == 3

    def test_all_ordered_newest_first(self, repo: JobRepository, tmp_path: Path) -> None:
        jobs = [_job(tmp_path) for _ in range(3)]
        for job in jobs:
            repo.save(job)
        result = repo.all()
        # created_at descending — last inserted should be first
        assert result[0].id == jobs[-1].id

    def test_all_respects_limit(self, repo: JobRepository, tmp_path: Path) -> None:
        for _ in range(5):
            repo.save(_job(tmp_path))
        assert len(repo.all(limit=2)) == 2

    def test_by_status_filters(self, repo: JobRepository, tmp_path: Path) -> None:
        pending = _job(tmp_path)
        failed  = _job(tmp_path)
        failed.mark_failed("E001", "err")
        repo.save(pending)
        repo.save(failed)
        assert len(repo.by_status(JobStatus.PENDING)) == 1
        assert len(repo.by_status(JobStatus.FAILED))  == 1

    def test_by_status_empty(self, repo: JobRepository, tmp_path: Path) -> None:
        repo.save(_job(tmp_path))
        assert repo.by_status(JobStatus.COMPLETED) == []

    def test_count(self, repo: JobRepository, tmp_path: Path) -> None:
        assert repo.count() == 0
        repo.save(_job(tmp_path))
        repo.save(_job(tmp_path))
        assert repo.count() == 2


# ── delete ────────────────────────────────────────────────────────────────────

class TestDelete:
    def test_delete_existing(self, repo: JobRepository, tmp_path: Path) -> None:
        job = _job(tmp_path)
        repo.save(job)
        assert repo.delete(job.id) is True
        assert repo.get(job.id) is None

    def test_delete_missing_returns_false(self, repo: JobRepository) -> None:
        assert repo.delete(uuid4()) is False

    def test_count_decreases_after_delete(self, repo: JobRepository, tmp_path: Path) -> None:
        job = _job(tmp_path)
        repo.save(job)
        repo.delete(job.id)
        assert repo.count() == 0


# ── persistence across instances ─────────────────────────────────────────────

class TestPersistence:
    def test_survives_reopen(self, tmp_path: Path) -> None:
        db = tmp_path / "persist.db"
        job = _job(tmp_path)
        job.mark_completed([tmp_path / "out.srt"])

        JobRepository(db).save(job)

        repo2 = JobRepository(db)
        restored = repo2.get(job.id)
        assert restored is not None
        assert restored.status == JobStatus.COMPLETED
        assert len(restored.output_files) == 1
