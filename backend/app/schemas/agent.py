from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
import uuid

from pydantic import BaseModel, Field

from app.models.enums import ColorMode, DeviceStatus, DuplexMode, JobStatus, PaperSize


class DeviceRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    selected_printer: Optional[str] = Field(default=None, max_length=255)


class DeviceRegisterResponse(BaseModel):
    device_id: uuid.UUID
    device_code: str
    name: str
    shop_id: uuid.UUID
    shop_code: str
    selected_printer: Optional[str]
    device_token: str
    notice: str = "Store this device_token securely; it will not be shown again."


class DeviceSummaryResponse(BaseModel):
    id: uuid.UUID
    device_code: str
    name: str
    selected_printer: Optional[str]
    printer_capabilities_json: Optional[Dict[str, Any]]
    status: DeviceStatus
    last_seen_at: Optional[datetime]
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentHeartbeatRequest(BaseModel):
    selected_printer: Optional[str] = Field(default=None, max_length=255)
    printers: Optional[List[str]] = None
    capabilities: Optional[Dict[str, Any]] = None


class AgentHeartbeatResponse(BaseModel):
    device_code: str
    shop_code: str
    status: DeviceStatus
    server_time: datetime


class ClaimedJobItemSchema(BaseModel):
    item_id: uuid.UUID
    original_filename: str
    file_size_bytes: int
    sha256_hash: str
    total_pdf_pages: int
    page_range_spec: str
    selected_page_count: int
    color_mode: ColorMode
    duplex_mode: DuplexMode
    paper_size: PaperSize
    copies: int
    download_url: str
    download_token: str


class ClaimedJobResponse(BaseModel):
    job_id: uuid.UUID
    job_code: str
    shop_code: str
    status: JobStatus
    retry_count: int
    lock_expires_at: datetime
    items: List[ClaimedJobItemSchema]


class AgentJobStatusUpdateRequest(BaseModel):
    status: Literal[
        "PROCESSING",
        "SUBMITTED_TO_SPOOLER",
        "COMPLETED",
        "FAILED",
        "NEEDS_MANUAL_CHECK",
    ]
    message: str = Field(default="", max_length=500)
    failure_reason: Optional[str] = Field(default=None, max_length=1000)
    retry_requested: bool = False


class AgentJobStatusUpdateResponse(BaseModel):
    job_id: uuid.UUID
    job_code: str
    status: JobStatus
    retry_count: int
    message: str


class LockRenewResponse(BaseModel):
    job_id: uuid.UUID
    job_code: str
    status: JobStatus
    lock_expires_at: datetime


class AgentJobCompleteRequest(BaseModel):
    message: str = Field(default="Print job completed in Windows spooler.", max_length=500)
