from datetime import datetime, timedelta, timezone
from pathlib import Path
import secrets
from typing import Optional
import uuid

import jwt
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_download_token, decode_token, generate_device_secret, hash_device_token
from app.models.device import Device
from app.models.enums import ActorType, DeviceStatus, JobStatus
from app.models.job import PrintJob, PrintJobItem, PrintJobLog
from app.models.payment import Payment
from app.models.shop import Shop
from app.models.user import User
from app.schemas.agent import (
    AgentHeartbeatRequest,
    AgentHeartbeatResponse,
    AgentJobStatusUpdateRequest,
    AgentJobStatusUpdateResponse,
    ClaimedJobItemSchema,
    ClaimedJobResponse,
    DeviceRegisterRequest,
    DeviceRegisterResponse,
    LockRenewResponse,
)
from app.schemas.job import (
    ManualJobStatusUpdateRequest,
    PrintJobDetailResponse,
    PrintJobItemDetailResponse,
    PrintJobLogResponse,
)
from app.services.audit_service import record_audit

MAX_RETRIES = 3
MAX_MANUAL_RETRIES = 5
LOCK_DURATION_MINUTES = 5

_AGENT_ALLOWED_TRANSITIONS = {
    JobStatus.PROCESSING: {
        JobStatus.PROCESSING,
        JobStatus.SUBMITTED_TO_SPOOLER,
        JobStatus.COMPLETED,
        JobStatus.FAILED,
        JobStatus.NEEDS_MANUAL_CHECK,
    },
    JobStatus.SUBMITTED_TO_SPOOLER: {
        JobStatus.COMPLETED,
        JobStatus.FAILED,
        JobStatus.NEEDS_MANUAL_CHECK,
    },
}

_MANUAL_ALLOWED_TRANSITIONS = {
    JobStatus.QUEUED: {JobStatus.CANCELLED},
    JobStatus.PROCESSING: {JobStatus.NEEDS_MANUAL_CHECK, JobStatus.FAILED},
    JobStatus.SUBMITTED_TO_SPOOLER: {JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.NEEDS_MANUAL_CHECK},
    JobStatus.NEEDS_MANUAL_CHECK: {JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.QUEUED},
    JobStatus.FAILED: {JobStatus.QUEUED},
}


def register_device_for_shop(
    db: Session,
    *,
    owner: User,
    shop: Shop,
    payload: DeviceRegisterRequest,
    ip_address: Optional[str] = None,
) -> DeviceRegisterResponse:
    device_code = f"DEV-{secrets.token_hex(3).upper()}"
    plain_token = generate_device_secret()

    device = Device(
        shop_id=shop.id,
        device_code=device_code,
        name=payload.name.strip(),
        token_hash=hash_device_token(plain_token),
        selected_printer=payload.selected_printer.strip() if payload.selected_printer else None,
        status=DeviceStatus.OFFLINE,
        is_active=True,
    )
    db.add(device)
    db.flush()

    record_audit(
        db,
        action="DEVICE_REGISTER",
        resource_type="device",
        resource_id=str(device.id),
        user_id=owner.id,
        shop_id=shop.id,
        ip_address=ip_address,
        metadata={"device_code": device_code},
    )
    db.commit()
    db.refresh(device)

    return DeviceRegisterResponse(
        device_id=device.id,
        device_code=device.device_code,
        name=device.name,
        shop_id=shop.id,
        shop_code=shop.shop_code,
        selected_printer=device.selected_printer,
        device_token=plain_token,
    )


def record_agent_heartbeat(
    db: Session,
    *,
    device: Device,
    payload: AgentHeartbeatRequest,
) -> AgentHeartbeatResponse:
    now = datetime.now(timezone.utc)
    device.status = DeviceStatus.ONLINE
    device.last_seen_at = now
    if payload.selected_printer is not None:
        device.selected_printer = payload.selected_printer
    caps = dict(device.printer_capabilities_json or {})
    if payload.printers is not None:
        caps["printers"] = payload.printers
    if payload.capabilities is not None:
        caps.update(payload.capabilities)
    if caps:
        device.printer_capabilities_json = caps

    db.commit()
    shop = db.scalar(select(Shop).where(Shop.id == device.shop_id))
    return AgentHeartbeatResponse(
        device_code=device.device_code,
        shop_code=shop.shop_code if shop else "",
        status=device.status,
        server_time=now,
    )


def _release_stale_locks(db: Session, *, shop_id: uuid.UUID, now: datetime) -> None:
    stale_jobs = db.scalars(
        select(PrintJob).where(
            PrintJob.shop_id == shop_id,
            PrintJob.status == JobStatus.PROCESSING,
            PrintJob.lock_expires_at.is_not(None),
            PrintJob.lock_expires_at < now,
        )
    ).all()
    for job in stale_jobs:
        if job.retry_count < MAX_RETRIES:
            job.status = JobStatus.QUEUED
            job.retry_count += 1
            msg = f"Processing lock expired; automatically requeued (retry {job.retry_count}/{MAX_RETRIES})."
        else:
            job.status = JobStatus.NEEDS_MANUAL_CHECK
            msg = "Processing lock expired after max retries; requires manual check."
        job.claimed_by_device_id = None
        job.locked_at = None
        job.lock_expires_at = None
        db.add(
            PrintJobLog(
                print_job_id=job.id,
                actor_type=ActorType.SYSTEM,
                actor_id="LOCK_SWEEPER",
                previous_status=JobStatus.PROCESSING.value,
                new_status=job.status.value,
                message=msg,
            )
        )


def sweep_stale_spooler_jobs(
    db: Session,
    *,
    shop_id: Optional[uuid.UUID] = None,
    now: Optional[datetime] = None,
    commit: bool = False,
) -> int:
    """Auto-complete SUBMITTED_TO_SPOOLER jobs stuck past SPOOLER_AUTO_COMPLETE_MINUTES."""
    settings = get_settings()
    current_time = now or datetime.now(timezone.utc)
    cutoff = current_time - timedelta(minutes=settings.SPOOLER_AUTO_COMPLETE_MINUTES)

    stmt = select(PrintJob).where(
        PrintJob.status == JobStatus.SUBMITTED_TO_SPOOLER,
        PrintJob.updated_at <= cutoff,
    )
    if shop_id is not None:
        stmt = stmt.where(PrintJob.shop_id == shop_id)

    stale_jobs = db.scalars(stmt).all()
    for job in stale_jobs:
        job.status = JobStatus.COMPLETED
        job.locked_at = None
        job.lock_expires_at = None
        job.updated_at = current_time
        db.add(
            PrintJobLog(
                print_job_id=job.id,
                actor_type=ActorType.SYSTEM,
                actor_id="SPOOLER_SWEEPER",
                previous_status=JobStatus.SUBMITTED_TO_SPOOLER.value,
                new_status=JobStatus.COMPLETED.value,
                message=(
                    "Auto-completed after remaining in SUBMITTED_TO_SPOOLER for more than "
                    f"{settings.SPOOLER_AUTO_COMPLETE_MINUTES} minutes."
                ),
            )
        )
    if commit and stale_jobs:
        db.commit()
    return len(stale_jobs)


def claim_next_job_for_device(db: Session, *, device: Device) -> Optional[ClaimedJobResponse]:
    now = datetime.now(timezone.utc)
    device.status = DeviceStatus.ONLINE
    device.last_seen_at = now

    _release_stale_locks(db, shop_id=device.shop_id, now=now)
    sweep_stale_spooler_jobs(db, shop_id=device.shop_id, now=now)

    candidate = db.scalar(
        select(PrintJob)
        .where(PrintJob.shop_id == device.shop_id, PrintJob.status == JobStatus.QUEUED)
        .order_by(PrintJob.created_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if not candidate:
        db.commit()
        return None

    lock_expires = now + timedelta(minutes=LOCK_DURATION_MINUTES)
    result = db.execute(
        update(PrintJob)
        .where(PrintJob.id == candidate.id, PrintJob.status == JobStatus.QUEUED)
        .values(
            status=JobStatus.PROCESSING,
            claimed_by_device_id=device.id,
            locked_at=now,
            lock_expires_at=lock_expires,
            updated_at=now,
        )
    )
    if result.rowcount != 1:
        db.rollback()
        return None

    db.add(
        PrintJobLog(
            print_job_id=candidate.id,
            actor_type=ActorType.AGENT,
            actor_id=device.device_code,
            previous_status=JobStatus.QUEUED.value,
            new_status=JobStatus.PROCESSING.value,
            message=f"Claimed and locked by Print Agent {device.device_code}.",
        )
    )
    db.commit()
    db.refresh(candidate)

    shop = db.scalar(select(Shop).where(Shop.id == device.shop_id))
    items = db.scalars(select(PrintJobItem).where(PrintJobItem.print_job_id == candidate.id)).all()
    settings = get_settings()

    claimed_items = []
    for item in items:
        dl_token = create_download_token(
            str(candidate.id),
            str(item.id),
            device.device_code,
        )
        claimed_items.append(
            ClaimedJobItemSchema(
                item_id=item.id,
                original_filename=item.original_filename,
                file_size_bytes=item.file_size_bytes,
                sha256_hash=item.sha256_hash,
                total_pdf_pages=item.total_pdf_pages,
                page_range_spec=item.page_range_spec,
                selected_page_count=item.selected_page_count,
                color_mode=item.color_mode,
                duplex_mode=item.duplex_mode,
                paper_size=item.paper_size,
                copies=item.copies,
                download_url=f"{settings.API_V1_PREFIX}/agent/jobs/{candidate.id}/items/{item.id}/download?download_token={dl_token}",
                download_token=dl_token,
            )
        )

    return ClaimedJobResponse(
        job_id=candidate.id,
        job_code=candidate.job_code,
        shop_code=shop.shop_code if shop else "",
        status=candidate.status,
        retry_count=candidate.retry_count,
        lock_expires_at=lock_expires,
        items=claimed_items,
    )


def get_claimed_pdf_for_device(
    db: Session,
    *,
    device: Device,
    job_id: uuid.UUID,
    item_id: uuid.UUID,
    download_token: str,
) -> tuple[Path, str]:
    try:
        decoded = decode_token(download_token, expected_type="agent_download")
        if (
            decoded.get("sub") != str(item_id)
            or decoded.get("job_id") != str(job_id)
            or decoded.get("device_code") != device.device_code
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Download token does not match device or job item.",
            )
    except HTTPException:
        raise
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired download token.",
        ) from exc

    job = db.scalar(select(PrintJob).where(PrintJob.id == job_id, PrintJob.shop_id == device.shop_id))
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Print job not found.")
    if job.claimed_by_device_id != device.id or job.status != JobStatus.PROCESSING:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Job is not actively claimed by this device.",
        )

    item = db.scalar(
        select(PrintJobItem).where(PrintJobItem.id == item_id, PrintJobItem.print_job_id == job.id)
    )
    if not item or item.file_deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PDF file not found or expired.",
        )

    file_path = Path(item.storage_path)
    if not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PDF file missing from storage.",
        )
    return file_path, item.original_filename


def renew_job_lock_for_device(
    db: Session,
    *,
    device: Device,
    job_id: uuid.UUID,
) -> LockRenewResponse:
    now = datetime.now(timezone.utc)
    job = db.scalar(
        select(PrintJob)
        .where(PrintJob.id == job_id, PrintJob.shop_id == device.shop_id)
        .with_for_update()
    )
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Print job not found.")
    if job.claimed_by_device_id != device.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the device holding the lock can renew it.",
        )
    if job.status != JobStatus.PROCESSING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot renew lock while job status is {job.status.value}.",
        )
    if job.lock_expires_at is not None:
        lock_exp = (
            job.lock_expires_at.replace(tzinfo=timezone.utc)
            if job.lock_expires_at.tzinfo is None
            else job.lock_expires_at
        )
        if lock_exp <= now:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Job lock has already expired.",
            )

    new_expires = now + timedelta(minutes=LOCK_DURATION_MINUTES)
    job.lock_expires_at = new_expires
    job.updated_at = now
    device.last_seen_at = now
    device.status = DeviceStatus.ONLINE
    db.commit()

    return LockRenewResponse(
        job_id=job.id,
        job_code=job.job_code,
        status=job.status,
        lock_expires_at=new_expires,
    )


def update_job_status_from_agent(
    db: Session,
    *,
    device: Device,
    job_id: uuid.UUID,
    payload: AgentJobStatusUpdateRequest,
) -> AgentJobStatusUpdateResponse:
    job = db.scalar(
        select(PrintJob)
        .where(PrintJob.id == job_id, PrintJob.shop_id == device.shop_id)
        .with_for_update()
    )
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Print job not found.")
    if job.claimed_by_device_id != device.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This print job is not claimed by the requesting device.",
        )

    target_status = JobStatus(payload.status)
    allowed = _AGENT_ALLOWED_TRANSITIONS.get(job.status, set())
    if target_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot transition job from {job.status.value} to {target_status.value}.",
        )

    prev_status = job.status
    now = datetime.now(timezone.utc)
    device.last_seen_at = now
    device.status = DeviceStatus.ONLINE

    if target_status == JobStatus.FAILED and payload.retry_requested and job.retry_count < MAX_RETRIES:
        job.retry_count += 1
        job.status = JobStatus.QUEUED
        job.claimed_by_device_id = None
        job.locked_at = None
        job.lock_expires_at = None
        job.failure_reason = payload.failure_reason or payload.message
        log_msg = (
            f"Agent reported failure ({job.failure_reason}); automatically requeued "
            f"(retry {job.retry_count}/{MAX_RETRIES})."
        )
    else:
        job.status = target_status
        if target_status == JobStatus.FAILED:
            job.failure_reason = payload.failure_reason or payload.message
        if target_status in (
            JobStatus.COMPLETED,
            JobStatus.FAILED,
            JobStatus.NEEDS_MANUAL_CHECK,
        ):
            job.locked_at = None
            job.lock_expires_at = None
        log_msg = payload.message.strip() or f"Agent updated status to {target_status.value}."

    db.add(
        PrintJobLog(
            print_job_id=job.id,
            actor_type=ActorType.AGENT,
            actor_id=device.device_code,
            previous_status=prev_status.value,
            new_status=job.status.value,
            message=log_msg,
        )
    )
    db.commit()
    db.refresh(job)

    return AgentJobStatusUpdateResponse(
        job_id=job.id,
        job_code=job.job_code,
        status=job.status,
        retry_count=job.retry_count,
        message=log_msg,
    )


def complete_job_from_agent(
    db: Session,
    *,
    device: Device,
    job_id: uuid.UUID,
    message: str = "Print job completed in Windows spooler.",
) -> AgentJobStatusUpdateResponse:
    return update_job_status_from_agent(
        db,
        device=device,
        job_id=job_id,
        payload=AgentJobStatusUpdateRequest(status="COMPLETED", message=message),
    )


def manual_update_job_status(
    db: Session,
    *,
    user: User,
    shop: Shop,
    job_id: uuid.UUID,
    payload: ManualJobStatusUpdateRequest,
    ip_address: Optional[str] = None,
) -> PrintJobDetailResponse:
    job = db.scalar(
        select(PrintJob)
        .where(PrintJob.id == job_id, PrintJob.shop_id == shop.id)
        .with_for_update()
    )
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Print job not found.")

    target_status = JobStatus(payload.status)
    allowed = _MANUAL_ALLOWED_TRANSITIONS.get(job.status, set())
    if target_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Transition from {job.status.value} to {target_status.value} is not permitted.",
        )

    prev_status = job.status
    if target_status == JobStatus.QUEUED:
        if job.retry_count >= MAX_MANUAL_RETRIES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Job has reached the maximum retry limit ({MAX_MANUAL_RETRIES}) and cannot be requeued.",
            )
        job.retry_count += 1
        job.claimed_by_device_id = None
        job.locked_at = None
        job.lock_expires_at = None
        job.failure_reason = None
    elif target_status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
        job.locked_at = None
        job.lock_expires_at = None

    job.status = target_status
    actor_type = ActorType.SHOP_OWNER if user.role.value == "SHOP_OWNER" else ActorType.STAFF
    msg = payload.message or f"Manual status update by {user.role.value} to {target_status.value}."

    db.add(
        PrintJobLog(
            print_job_id=job.id,
            actor_type=actor_type,
            actor_id=str(user.id),
            previous_status=prev_status.value,
            new_status=job.status.value,
            message=msg,
        )
    )
    record_audit(
        db,
        action="JOB_MANUAL_STATUS_UPDATE",
        resource_type="print_job",
        resource_id=str(job.id),
        user_id=user.id,
        shop_id=shop.id,
        ip_address=ip_address,
        metadata={"from": prev_status.value, "to": job.status.value},
    )
    db.commit()
    return build_job_detail(db, job=job)


def build_job_detail(db: Session, *, job: PrintJob) -> PrintJobDetailResponse:
    items = db.scalars(select(PrintJobItem).where(PrintJobItem.print_job_id == job.id)).all()
    logs = db.scalars(
        select(PrintJobLog)
        .where(PrintJobLog.print_job_id == job.id)
        .order_by(PrintJobLog.created_at.asc())
    ).all()
    payment = db.scalar(select(Payment).where(Payment.print_job_id == job.id))
    return PrintJobDetailResponse(
        id=job.id,
        job_code=job.job_code,
        shop_id=job.shop_id,
        claimed_by_device_id=job.claimed_by_device_id,
        status=job.status,
        total_amount=job.total_amount,
        currency=job.currency,
        retry_count=job.retry_count,
        failure_reason=job.failure_reason,
        locked_at=job.locked_at,
        lock_expires_at=job.lock_expires_at,
        created_at=job.created_at,
        updated_at=job.updated_at,
        payment_status=payment.payment_status if payment else None,
        transaction_id=payment.transaction_id if payment else None,
        items=[PrintJobItemDetailResponse.model_validate(i) for i in items],
        logs=[PrintJobLogResponse.model_validate(l) for l in logs],
    )
