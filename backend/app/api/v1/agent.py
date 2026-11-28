from typing import Optional
import uuid

from fastapi import APIRouter, Body, Depends, Query, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_device, get_current_shop, require_roles
from app.db.session import get_db
from app.models.device import Device
from app.models.enums import UserRole
from app.models.shop import Shop
from app.models.user import User
from app.schemas.agent import (
    AgentHeartbeatRequest,
    AgentHeartbeatResponse,
    AgentJobCompleteRequest,
    AgentJobStatusUpdateRequest,
    AgentJobStatusUpdateResponse,
    ClaimedJobResponse,
    DeviceRegisterRequest,
    DeviceRegisterResponse,
    LockRenewResponse,
)
from app.services.job_queue_service import (
    claim_next_job_for_device,
    complete_job_from_agent,
    get_claimed_pdf_for_device,
    record_agent_heartbeat,
    register_device_for_shop,
    renew_job_lock_for_device,
    update_job_status_from_agent,
)

router = APIRouter(prefix="/agent", tags=["Print Agent"])


@router.post("/devices/register", response_model=DeviceRegisterResponse, status_code=status.HTTP_201_CREATED)
def register_agent_device(
    request: Request,
    payload: DeviceRegisterRequest,
    current_user: User = Depends(require_roles(UserRole.SHOP_OWNER)),
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    return register_device_for_shop(db, owner=current_user, shop=shop, payload=payload, ip_address=ip)


@router.post("/heartbeat", response_model=AgentHeartbeatResponse)
def agent_heartbeat(
    payload: AgentHeartbeatRequest,
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
):
    return record_agent_heartbeat(db, device=device, payload=payload)


@router.post("/jobs/claim", response_model=ClaimedJobResponse, responses={204: {"description": "No queued jobs available"}})
def claim_job(
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
):
    claimed = claim_next_job_for_device(db, device=device)
    if not claimed:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return claimed


@router.get("/jobs/{job_id}/items/{item_id}/download")
def download_claimed_pdf(
    job_id: uuid.UUID,
    item_id: uuid.UUID,
    download_token: str = Query(...),
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
):
    file_path, original_name = get_claimed_pdf_for_device(
        db,
        device=device,
        job_id=job_id,
        item_id=item_id,
        download_token=download_token,
    )
    return FileResponse(
        path=str(file_path),
        media_type="application/pdf",
        filename=original_name,
    )


@router.post("/jobs/{job_id}/renew-lock", response_model=LockRenewResponse)
def renew_job_lock(
    job_id: uuid.UUID,
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
):
    return renew_job_lock_for_device(db, device=device, job_id=job_id)


@router.post("/jobs/{job_id}/status", response_model=AgentJobStatusUpdateResponse)
def report_job_status(
    job_id: uuid.UUID,
    payload: AgentJobStatusUpdateRequest,
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
):
    return update_job_status_from_agent(db, device=device, job_id=job_id, payload=payload)


@router.post("/jobs/{job_id}/complete", response_model=AgentJobStatusUpdateResponse)
def complete_job(
    job_id: uuid.UUID,
    payload: Optional[AgentJobCompleteRequest] = Body(default=None),
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
):
    msg = payload.message if payload else "Print job completed in Windows spooler."
    return complete_job_from_agent(db, device=device, job_id=job_id, message=msg)
