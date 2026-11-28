from datetime import datetime
from decimal import Decimal
from typing import List, Optional
import uuid

from pydantic import BaseModel

from app.models.enums import (
    DeviceStatus,
    JobStatus,
    OrderStatus,
    PaymentMode,
    PaymentStatus,
    SubscriptionStatus,
)
from app.schemas.payment import OrderItemSummary


class OwnerDashboardMetricsResponse(BaseModel):
    shop_code: str
    shop_name: str
    total_orders: int
    todays_orders: int
    pending_print_jobs: int
    completed_print_jobs: int
    failed_print_jobs: int
    todays_revenue: Decimal
    total_revenue: Decimal
    currency: str
    online_devices: int
    total_devices: int


class OwnerOrderResponse(BaseModel):
    order_id: uuid.UUID
    order_code: str
    order_status: OrderStatus
    amount: Decimal
    currency: str
    payment_id: Optional[uuid.UUID] = None
    payment_status: Optional[PaymentStatus] = None
    payment_mode: Optional[PaymentMode] = None
    transaction_id: Optional[str] = None
    job_id: Optional[uuid.UUID] = None
    job_code: Optional[str] = None
    job_status: Optional[JobStatus] = None
    items: List[OrderItemSummary]
    created_at: datetime


class AdminShopListItem(BaseModel):
    id: uuid.UUID
    shop_code: str
    name: str
    mobile: str
    email: str
    address: str
    is_active: bool
    supports_a3: bool
    supports_color: bool
    supports_duplex: bool
    subscription_plan: str
    subscription_status: SubscriptionStatus
    device_count: int
    job_count: int
    created_at: datetime


class AdminSubscriptionUpdateRequest(BaseModel):
    plan_name: str
    status: SubscriptionStatus


class AdminDeviceItem(BaseModel):
    id: uuid.UUID
    device_code: str
    name: str
    shop_id: uuid.UUID
    shop_code: str
    shop_name: str
    selected_printer: Optional[str]
    status: DeviceStatus
    last_seen_at: Optional[datetime]
    is_active: bool


class AdminOverviewResponse(BaseModel):
    total_shops: int
    active_shops: int
    total_devices: int
    online_devices: int
    total_jobs: int
    queued_jobs: int
    completed_jobs: int
    failed_jobs: int
    successful_payments: int
    total_revenue: Decimal
    payment_mode: str
    database_status: str


class AuditLogItemResponse(BaseModel):
    id: uuid.UUID
    user_id: Optional[uuid.UUID]
    shop_id: Optional[uuid.UUID]
    action: str
    resource_type: str
    resource_id: Optional[str]
    ip_address: Optional[str]
    metadata_json: Optional[dict]
    created_at: datetime

    model_config = {"from_attributes": True}
