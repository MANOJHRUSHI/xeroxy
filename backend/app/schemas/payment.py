from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional
import uuid

from pydantic import BaseModel, Field

from app.models.enums import (
    ColorMode,
    DuplexMode,
    JobStatus,
    OrderStatus,
    PaperSize,
    PaymentMode,
    PaymentStatus,
)


class CreateOrderRequest(BaseModel):
    upload_id: uuid.UUID
    upload_token: str
    page_range_spec: str = Field(default="ALL", min_length=1, max_length=120)
    color_mode: ColorMode = ColorMode.BW
    duplex_mode: DuplexMode = DuplexMode.SINGLE
    paper_size: PaperSize = PaperSize.A4
    copies: int = Field(default=1, ge=1, le=100)


class CreateOrderResponse(BaseModel):
    order_id: uuid.UUID
    order_code: str
    order_status: OrderStatus
    order_access_token: str
    payment_id: uuid.UUID
    payment_status: PaymentStatus
    payment_mode: PaymentMode
    amount: Decimal
    currency: str
    shop_code: str
    shop_name: str
    is_demo_payment: bool = True
    notice: str = "DEMO PAYMENT ONLY: No real money will be charged."


class DemoPaymentPayRequest(BaseModel):
    order_code: str = Field(..., min_length=4, max_length=32)
    order_access_token: Optional[str] = None
    expected_amount: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"))
    payment_method: Literal["DEMO_GATEWAY", "DEMO_UPI", "DEMO_CARD"] = "DEMO_GATEWAY"
    simulate_outcome: Literal["SUCCESS", "FAILED"] = "SUCCESS"


class DemoPaymentCancelRequest(BaseModel):
    order_code: str = Field(..., min_length=4, max_length=32)
    order_access_token: Optional[str] = None
    reason: Optional[str] = Field(default="Cancelled by customer", max_length=255)


class DemoPaymentActionResponse(BaseModel):
    payment_id: uuid.UUID
    order_id: uuid.UUID
    order_code: str
    order_status: OrderStatus
    transaction_id: Optional[str]
    payment_method: str
    payment_status: PaymentStatus
    payment_mode: PaymentMode
    amount: Decimal
    currency: str
    print_job_created: bool
    job_id: Optional[uuid.UUID] = None
    job_code: Optional[str] = None
    job_status: Optional[JobStatus] = None
    message: str


class OrderItemSummary(BaseModel):
    original_filename: str
    total_pdf_pages: int
    page_range_spec: str
    selected_page_count: int
    color_mode: ColorMode
    duplex_mode: DuplexMode
    paper_size: PaperSize
    copies: int
    calculated_price: Decimal


class OrderStatusResponse(BaseModel):
    order_id: uuid.UUID
    order_code: str
    order_status: OrderStatus
    shop_code: str
    amount: Decimal
    currency: str
    payment_id: uuid.UUID
    payment_status: PaymentStatus
    payment_mode: PaymentMode
    payment_method: str
    transaction_id: Optional[str]
    print_job_created: bool
    job_id: Optional[uuid.UUID] = None
    job_code: Optional[str] = None
    job_status: Optional[JobStatus] = None
    items: list[OrderItemSummary]
    created_at: datetime
    updated_at: datetime
