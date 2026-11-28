from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import JobStatus
from app.models.job import PrintJob, PrintJobItem
from app.schemas.job import RetentionCleanupResponse
from app.services.job_queue_service import sweep_stale_spooler_jobs

ACTIVE_JOB_STATUSES = (
    JobStatus.QUEUED,
    JobStatus.PROCESSING,
    JobStatus.SUBMITTED_TO_SPOOLER,
)


def cleanup_expired_files(db: Session, *, now: Optional[datetime] = None) -> RetentionCleanupResponse:
    """Delete expired uploaded PDFs from disk while preserving files for active print jobs."""
    current_time = now or datetime.now(timezone.utc)
    sweep_stale_spooler_jobs(db, now=current_time)
    expired_items = db.scalars(
        select(PrintJobItem).where(
            PrintJobItem.expires_at <= current_time,
            PrintJobItem.file_deleted_at.is_(None),
        )
    ).all()

    cleaned = 0
    freed_bytes = 0
    for item in expired_items:
        if item.print_job_id is not None:
            job_status = db.scalar(
                select(PrintJob.status).where(PrintJob.id == item.print_job_id)
            )
            if job_status in ACTIVE_JOB_STATUSES:
                continue

        path = Path(item.storage_path)
        if path.exists() and path.is_file():
            try:
                freed_bytes += path.stat().st_size
                path.unlink()
            except OSError:
                continue
        item.file_deleted_at = current_time
        cleaned += 1

    db.commit()
    return RetentionCleanupResponse(expired_items_cleaned=cleaned, freed_bytes=freed_bytes)
