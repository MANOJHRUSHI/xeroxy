from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_shop, require_roles
from app.db.session import get_db
from app.models.device import Device
from app.models.enums import DeviceStatus, JobStatus, PaymentStatus, UserRole
from app.models.job import Order, PrintJob, PrintJobItem
from app.models.payment import Payment
from app.models.shop import QRCode, Shop, ShopPricing, ShopStaff
from app.models.user import User
from app.schemas.agent import DeviceSummaryResponse
from app.schemas.dashboard import OwnerDashboardMetricsResponse, OwnerOrderResponse
from app.schemas.job import ManualJobStatusUpdateRequest, PrintJobDetailResponse
from app.schemas.payment import OrderItemSummary
from app.schemas.shop import (
    PricingResponse,
    PricingUpdateRequest,
    ShopDetailResponse,
    ShopUpdateRequest,
    StaffCreateRequest,
    StaffResponse,
)
from app.services.audit_service import record_audit
from app.services.auth_service import create_staff_account
from app.services.job_queue_service import (
    build_job_detail,
    manual_update_job_status,
    sweep_stale_spooler_jobs,
)
from app.services.qr_service import build_shop_customer_url

router = APIRouter(prefix="/owner", tags=["Shop Owner & Staff"])


@router.get("/dashboard", response_model=OwnerDashboardMetricsResponse)
def get_owner_dashboard(
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    sweep_stale_spooler_jobs(db, shop_id=shop.id, commit=True)
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    total_orders = db.scalar(select(func.count(Order.id)).where(Order.shop_id == shop.id)) or 0
    todays_orders = (
        db.scalar(
            select(func.count(Order.id)).where(Order.shop_id == shop.id, Order.created_at >= today_start)
        )
        or 0
    )

    pending_statuses = (
        JobStatus.QUEUED,
        JobStatus.PROCESSING,
        JobStatus.SUBMITTED_TO_SPOOLER,
        JobStatus.NEEDS_MANUAL_CHECK,
    )
    pending_jobs = (
        db.scalar(
            select(func.count(PrintJob.id)).where(
                PrintJob.shop_id == shop.id, PrintJob.status.in_(pending_statuses)
            )
        )
        or 0
    )
    completed_jobs = (
        db.scalar(
            select(func.count(PrintJob.id)).where(
                PrintJob.shop_id == shop.id, PrintJob.status == JobStatus.COMPLETED
            )
        )
        or 0
    )
    failed_jobs = (
        db.scalar(
            select(func.count(PrintJob.id)).where(
                PrintJob.shop_id == shop.id, PrintJob.status == JobStatus.FAILED
            )
        )
        or 0
    )

    todays_revenue = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.shop_id == shop.id,
            Payment.payment_status == PaymentStatus.SUCCESS,
            Payment.verified_at >= today_start,
        )
    ) or Decimal("0.00")
    total_revenue = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.shop_id == shop.id,
            Payment.payment_status == PaymentStatus.SUCCESS,
        )
    ) or Decimal("0.00")

    total_devices = db.scalar(select(func.count(Device.id)).where(Device.shop_id == shop.id)) or 0
    online_devices = (
        db.scalar(
            select(func.count(Device.id)).where(
                Device.shop_id == shop.id,
                Device.is_active.is_(True),
                Device.status == DeviceStatus.ONLINE,
            )
        )
        or 0
    )
    pricing = db.scalar(select(ShopPricing).where(ShopPricing.shop_id == shop.id))

    return OwnerDashboardMetricsResponse(
        shop_code=shop.shop_code,
        shop_name=shop.name,
        total_orders=total_orders,
        todays_orders=todays_orders,
        pending_print_jobs=pending_jobs,
        completed_print_jobs=completed_jobs,
        failed_print_jobs=failed_jobs,
        todays_revenue=Decimal(todays_revenue),
        total_revenue=Decimal(total_revenue),
        currency=pricing.currency if pricing else "INR",
        online_devices=online_devices,
        total_devices=total_devices,
    )


@router.get("/orders", response_model=List[OwnerOrderResponse])
def list_shop_orders(
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    orders = db.scalars(
        select(Order).where(Order.shop_id == shop.id).order_by(Order.created_at.desc())
    ).all()
    results: List[OwnerOrderResponse] = []
    for o in orders:
        payment = db.scalar(
            select(Payment).where(Payment.order_id == o.id).order_by(Payment.created_at.desc())
        )
        job = db.scalar(select(PrintJob).where(PrintJob.id == o.print_job_id)) if o.print_job_id else None
        items = db.scalars(select(PrintJobItem).where(PrintJobItem.order_id == o.id)).all()
        results.append(
            OwnerOrderResponse(
                order_id=o.id,
                order_code=o.order_code,
                order_status=o.status,
                amount=o.total_amount,
                currency=o.currency,
                payment_id=payment.payment_id if payment else None,
                payment_status=payment.payment_status if payment else None,
                payment_mode=payment.payment_mode if payment else None,
                transaction_id=payment.transaction_id if payment else None,
                job_id=job.id if job else None,
                job_code=job.job_code if job else None,
                job_status=job.status if job else None,
                items=[
                    OrderItemSummary(
                        original_filename=i.original_filename,
                        total_pdf_pages=i.total_pdf_pages,
                        page_range_spec=i.page_range_spec,
                        selected_page_count=i.selected_page_count,
                        color_mode=i.color_mode,
                        duplex_mode=i.duplex_mode,
                        paper_size=i.paper_size,
                        copies=i.copies,
                        calculated_price=i.calculated_price,
                    )
                    for i in items
                ],
                created_at=o.created_at,
            )
        )
    return results


@router.get("/shop", response_model=ShopDetailResponse)
def get_owner_shop(
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    pricing = db.scalar(select(ShopPricing).where(ShopPricing.shop_id == shop.id))
    qr = db.scalar(select(QRCode).where(QRCode.shop_id == shop.id))
    return ShopDetailResponse(
        id=shop.id,
        shop_code=shop.shop_code,
        name=shop.name,
        mobile=shop.mobile,
        email=shop.email,
        address=shop.address,
        is_active=shop.is_active,
        supports_a3=shop.supports_a3,
        supports_color=shop.supports_color,
        supports_duplex=shop.supports_duplex,
        qr_target_url=build_shop_customer_url(shop.shop_code),
        qr_download_url=f"/api/v1/shops/{shop.shop_code}/qr",
        pricing=PricingResponse.model_validate(pricing) if pricing else None,
        created_at=shop.created_at,
    )


@router.put("/shop", response_model=ShopDetailResponse)
def update_owner_shop(
    request: Request,
    payload: ShopUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.SHOP_OWNER)),
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(shop, field, value)

    record_audit(
        db,
        action="SHOP_UPDATE",
        resource_type="shop",
        resource_id=str(shop.id),
        user_id=current_user.id,
        shop_id=shop.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(shop)
    return get_owner_shop(shop=shop, db=db)


@router.get("/pricing", response_model=PricingResponse)
def get_shop_pricing(
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    pricing = db.scalar(select(ShopPricing).where(ShopPricing.shop_id == shop.id))
    if not pricing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pricing not found.")
    return pricing


@router.put("/pricing", response_model=PricingResponse)
def update_shop_pricing(
    request: Request,
    payload: PricingUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.SHOP_OWNER)),
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    pricing = db.scalar(select(ShopPricing).where(ShopPricing.shop_id == shop.id))
    if not pricing:
        pricing = ShopPricing(shop_id=shop.id)
        db.add(pricing)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(pricing, field, value)

    record_audit(
        db,
        action="SHOP_PRICING_UPDATE",
        resource_type="shop_pricing",
        resource_id=str(pricing.id),
        user_id=current_user.id,
        shop_id=shop.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(pricing)
    return pricing


@router.get("/staff", response_model=List[StaffResponse])
def list_shop_staff(
    _: User = Depends(require_roles(UserRole.SHOP_OWNER)),
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(ShopStaff, User)
        .join(User, ShopStaff.user_id == User.id)
        .where(ShopStaff.shop_id == shop.id)
        .order_by(ShopStaff.created_at.desc())
    ).all()
    return [
        StaffResponse(
            staff_id=staff.id,
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            mobile=user.mobile,
            is_active=staff.is_active and user.is_active,
            created_at=staff.created_at,
        )
        for staff, user in rows
    ]


@router.post("/staff", response_model=StaffResponse, status_code=status.HTTP_201_CREATED)
def add_shop_staff(
    request: Request,
    payload: StaffCreateRequest,
    current_user: User = Depends(require_roles(UserRole.SHOP_OWNER)),
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    staff_link, staff_user = create_staff_account(
        db,
        owner=current_user,
        shop=shop,
        full_name=payload.full_name,
        email=payload.email,
        mobile=payload.mobile,
        password=payload.password,
        ip_address=request.client.host if request.client else None,
    )
    return StaffResponse(
        staff_id=staff_link.id,
        user_id=staff_user.id,
        full_name=staff_user.full_name,
        email=staff_user.email,
        mobile=staff_user.mobile,
        is_active=staff_link.is_active,
        created_at=staff_link.created_at,
    )


@router.patch("/staff/{staff_id}/toggle", response_model=StaffResponse)
def toggle_shop_staff(
    staff_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.SHOP_OWNER)),
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    staff_link = db.scalar(
        select(ShopStaff).where(ShopStaff.id == staff_id, ShopStaff.shop_id == shop.id)
    )
    if not staff_link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Staff member not found in your shop.",
        )
    user = db.scalar(select(User).where(User.id == staff_link.user_id))
    staff_link.is_active = not staff_link.is_active
    if user:
        user.is_active = staff_link.is_active
    record_audit(
        db,
        action="STAFF_TOGGLE",
        resource_type="shop_staff",
        resource_id=str(staff_link.id),
        user_id=current_user.id,
        shop_id=shop.id,
        metadata={"is_active": staff_link.is_active},
    )
    db.commit()
    return StaffResponse(
        staff_id=staff_link.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        mobile=user.mobile,
        is_active=staff_link.is_active,
        created_at=staff_link.created_at,
    )


@router.get("/devices", response_model=List[DeviceSummaryResponse])
def list_shop_devices(
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    devices = db.scalars(
        select(Device).where(Device.shop_id == shop.id).order_by(Device.created_at.desc())
    ).all()
    return [DeviceSummaryResponse.model_validate(d) for d in devices]


@router.patch("/devices/{device_id}/toggle", response_model=DeviceSummaryResponse)
def toggle_shop_device(
    device_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.SHOP_OWNER)),
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    device = db.scalar(select(Device).where(Device.id == device_id, Device.shop_id == shop.id))
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found in your shop.")
    device.is_active = not device.is_active
    record_audit(
        db,
        action="DEVICE_TOGGLE",
        resource_type="device",
        resource_id=str(device.id),
        user_id=current_user.id,
        shop_id=shop.id,
        metadata={"is_active": device.is_active},
    )
    db.commit()
    db.refresh(device)
    return DeviceSummaryResponse.model_validate(device)


@router.get("/jobs", response_model=List[PrintJobDetailResponse])
def list_shop_jobs(
    status_filter: Optional[JobStatus] = Query(default=None, alias="status"),
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    sweep_stale_spooler_jobs(db, shop_id=shop.id, commit=True)
    stmt = select(PrintJob).where(PrintJob.shop_id == shop.id)
    if status_filter is not None:
        stmt = stmt.where(PrintJob.status == status_filter)
    jobs = db.scalars(stmt.order_by(PrintJob.created_at.desc())).all()
    return [build_job_detail(db, job=j) for j in jobs]


@router.get("/jobs/{job_id}", response_model=PrintJobDetailResponse)
def get_shop_job_detail(
    job_id: uuid.UUID,
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    job = db.scalar(select(PrintJob).where(PrintJob.id == job_id, PrintJob.shop_id == shop.id))
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Print job not found.")
    return build_job_detail(db, job=job)


@router.patch("/jobs/{job_id}/status", response_model=PrintJobDetailResponse)
def update_shop_job_status(
    request: Request,
    job_id: uuid.UUID,
    payload: ManualJobStatusUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.SHOP_OWNER, UserRole.STAFF)),
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    return manual_update_job_status(
        db,
        user=current_user,
        shop=shop,
        job_id=job_id,
        payload=payload,
        ip_address=ip,
    )


@router.post("/jobs/{job_id}/complete", response_model=PrintJobDetailResponse)
def complete_shop_job(
    request: Request,
    job_id: uuid.UUID,
    message: Optional[str] = Body(default=None, embed=True),
    current_user: User = Depends(require_roles(UserRole.SHOP_OWNER, UserRole.STAFF)),
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    return manual_update_job_status(
        db,
        user=current_user,
        shop=shop,
        job_id=job_id,
        payload=ManualJobStatusUpdateRequest(
            status="COMPLETED",
            message=message or "Marked completed from shop dashboard.",
        ),
        ip_address=ip,
    )
