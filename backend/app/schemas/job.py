from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional
import uuid

from pydantic import BaseModel, Field

from app.models.enums import ActorType, ColorMode, DuplexMode, JobStatus, PaperSize, PaymentStatus


class PrintJobLogResponse(BaseModel):
    id: uuid.UUID
    actor_type: ActorType
    actor_id: Optional[str]
    previous_status: Optional[str]
    new_status: str
    message: str
    created_at: datetime

    model_config = {"from_attributes": True}


class PrintJobItemDetailResponse(BaseModel):
    id: uuid.UUID
    original_filename: str
    file_size_bytes: int
    total_pdf_pages: int
    page_range_spec: str
    selected_page_count: int
    color_mode: ColorMode
    duplex_mode: DuplexMode
    paper_size: PaperSize
    copies: int
    calculated_price: Decimal
    expires_at: datetime
    file_deleted_at: Optional[datetime]

    model_config = {"from_attributes": True}


class PrintJobDetailResponse(BaseModel):
    id: uuid.UUID
    job_code: str
    shop_id: uuid.UUID
    claimed_by_device_id: Optional[uuid.UUID]
    status: JobStatus
    total_amount: Decimal
    currency: str
    retry_count: int
    failure_reason: Optional[str]
    locked_at: Optional[datetime]
    lock_expires_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    payment_status: Optional[PaymentStatus] = None
    transaction_id: Optional[str] = None
    items: List[PrintJobItemDetailResponse]
    logs: List[PrintJobLogResponse]


class ManualJobStatusUpdateRequest(BaseModel):
    status: Literal["QUEUED", "COMPLETED", "FAILED", "CANCELLED", "NEEDS_MANUAL_CHECK"]
    message: Optional[str] = Field(default=None, max_length=500)


class RetentionCleanupResponse(BaseModel):
    expired_items_cleaned: int
    freed_bytes: int
