from datetime import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, Field

from app.models.enums import ColorMode, DuplexMode, PaperSize


class PdfUploadResponse(BaseModel):
    upload_id: uuid.UUID
    upload_token: str
    original_filename: str
    file_size_bytes: int
    total_pdf_pages: int
    sha256_hash: str
    expires_at: datetime


class PriceCalculationRequest(BaseModel):
    upload_id: uuid.UUID
    upload_token: str
    page_range_spec: str = Field(default="ALL", min_length=1, max_length=120)
    color_mode: ColorMode = ColorMode.BW
    duplex_mode: DuplexMode = DuplexMode.SINGLE
    paper_size: PaperSize = PaperSize.A4
    copies: int = Field(default=1, ge=1, le=100)


class PriceBreakdownResponse(BaseModel):
    upload_id: uuid.UUID
    shop_code: str
    total_pdf_pages: int
    selected_page_count: int
    selected_pages_preview: str
    copies: int
    color_mode: ColorMode
    duplex_mode: DuplexMode
    paper_size: PaperSize
    currency: str
    base_rate_per_page: Decimal
    paper_surcharge_per_page: Decimal
    effective_page_rate: Decimal
    pages_subtotal: Decimal
    duplex_or_sided_fee: Decimal
    copy_handling_fee: Decimal
    minimum_adjustment: Decimal
    final_amount: Decimal
