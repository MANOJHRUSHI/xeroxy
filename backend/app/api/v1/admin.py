from decimal import Decimal
from pathlib import Path
from typing import List
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import get_settings
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.device import Device
from app.models.enums import DeviceStatus, JobStatus, PaymentStatus, SubscriptionStatus, UserRole
from app.models.job import PrintJob, PrintJobItem
from app.models.payment import Payment
from app.models.shop import QRCode, Shop, ShopStaff, Subscription
from app.models.user import User
from app.schemas.dashboard import (
    AdminDeviceItem,
    AdminOverviewResponse,
    AdminShopListItem,
    AdminSubscriptionUpdateRequest,
    AuditLogItemResponse,
)
from app.schemas.job import PrintJobDetailResponse, RetentionCleanupResponse
from app.schemas.shop import ShopDetailResponse
from app.services.audit_service import record_audit
from app.services.job_queue_service import build_job_detail
from app.services.retention_service import cleanup_expired_files

router = APIRouter(prefix="/admin", tags=["Super Admin"])


class ShopStatusUpdate(BaseModel):
    is_active: bool


@router.get("/overview", response_model=AdminOverviewResponse)
def admin_overview(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    db.execute(text("SELECT 1"))
    settings = get_settings()

    total_shops = db.scalar(select(func.count(Shop.id))) or 0
    active_shops = db.scalar(select(func.count(Shop.id)).where(Shop.is_active.is_(True))) or 0
    total_devices = db.scalar(select(func.count(Device.id))) or 0
    online_devices = (
        db.scalar(
            select(func.count(Device.id)).where(
                Device.is_active.is_(True), Device.status == DeviceStatus.ONLINE
            )
        )
        or 0
    )
    total_jobs = db.scalar(select(func.count(PrintJob.id))) or 0
    queued_jobs = (
        db.scalar(select(func.count(PrintJob.id)).where(PrintJob.status == JobStatus.QUEUED)) or 0
    )
    completed_jobs = (
        db.scalar(select(func.count(PrintJob.id)).where(PrintJob.status == JobStatus.COMPLETED)) or 0
    )
    failed_jobs = (
        db.scalar(select(func.count(PrintJob.id)).where(PrintJob.status == JobStatus.FAILED)) or 0
    )
    successful_payments = (
        db.scalar(
            select(func.count(Payment.payment_id)).where(
                Payment.payment_status == PaymentStatus.SUCCESS
            )
        )
        or 0
    )
    total_revenue = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.payment_status == PaymentStatus.SUCCESS
        )
    ) or Decimal("0.00")

    return AdminOverviewResponse(
        total_shops=total_shops,
        active_shops=active_shops,
        total_devices=total_devices,
        online_devices=online_devices,
        total_jobs=total_jobs,
        queued_jobs=queued_jobs,
        completed_jobs=completed_jobs,
        failed_jobs=failed_jobs,
        successful_payments=successful_payments,
        total_revenue=Decimal(total_revenue),
        payment_mode=settings.PAYMENT_MODE,
        database_status="connected",
    )


@router.get("/shops", response_model=List[AdminShopListItem])
def list_all_shops(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    shops = db.scalars(select(Shop).order_by(Shop.created_at.desc())).all()
    items: List[AdminShopListItem] = []
    for s in shops:
        sub = db.scalar(select(Subscription).where(Subscription.shop_id == s.id))
        dev_count = db.scalar(select(func.count(Device.id)).where(Device.shop_id == s.id)) or 0
        job_count = db.scalar(select(func.count(PrintJob.id)).where(PrintJob.shop_id == s.id)) or 0
        items.append(
            AdminShopListItem(
                id=s.id,
                shop_code=s.shop_code,
                name=s.name,
                mobile=s.mobile,
                email=s.email,
                address=s.address,
                is_active=s.is_active,
                supports_a3=s.supports_a3,
                supports_color=s.supports_color,
                supports_duplex=s.supports_duplex,
                subscription_plan=sub.plan_name if sub else "FREE_TRIAL",
                subscription_status=sub.status if sub else SubscriptionStatus.TRIAL,
                device_count=dev_count,
                job_count=job_count,
                created_at=s.created_at,
            )
        )
    return items


@router.patch("/shops/{shop_id}/status", response_model=ShopDetailResponse)
def update_shop_status(
    shop_id: uuid.UUID,
    payload: ShopStatusUpdate,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    shop = db.scalar(select(Shop).where(Shop.id == shop_id))
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    shop.is_active = payload.is_active
    record_audit(
        db,
        action="ADMIN_SHOP_STATUS_UPDATE",
        resource_type="shop",
        resource_id=str(shop.id),
        user_id=admin_user.id,
        shop_id=shop.id,
        metadata={"is_active": payload.is_active},
    )
    db.commit()
    db.refresh(shop)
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
        qr_download_url=f"/api/v1/shops/{shop.shop_code}/qr",
        created_at=shop.created_at,
    )


@router.patch("/shops/{shop_id}/subscription", response_model=AdminShopListItem)
def update_shop_subscription(
    shop_id: uuid.UUID,
    payload: AdminSubscriptionUpdateRequest,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    shop = db.scalar(select(Shop).where(Shop.id == shop_id))
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    sub = db.scalar(select(Subscription).where(Subscription.shop_id == shop.id))
    if not sub:
        sub = Subscription(shop_id=shop.id)
        db.add(sub)
    sub.plan_name = payload.plan_name.strip()
    sub.status = payload.status

    record_audit(
        db,
        action="ADMIN_SUBSCRIPTION_UPDATE",
        resource_type="subscription",
        resource_id=str(shop.id),
        user_id=admin_user.id,
        shop_id=shop.id,
        metadata={"plan_name": sub.plan_name, "status": sub.status.value},
    )
    db.commit()
    dev_count = db.scalar(select(func.count(Device.id)).where(Device.shop_id == shop.id)) or 0
    job_count = db.scalar(select(func.count(PrintJob.id)).where(PrintJob.shop_id == shop.id)) or 0
    return AdminShopListItem(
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
        subscription_plan=sub.plan_name,
        subscription_status=sub.status,
        device_count=dev_count,
        job_count=job_count,
        created_at=shop.created_at,
    )


@router.delete("/shops/{shop_id}", status_code=status.HTTP_200_OK)
def delete_shop(
    shop_id: uuid.UUID,
    force: bool = Query(default=False),
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    shop = db.scalar(select(Shop).where(Shop.id == shop_id))
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")

    active_jobs = db.scalars(
        select(PrintJob).where(
            PrintJob.shop_id == shop.id,
            PrintJob.status.in_([JobStatus.QUEUED, JobStatus.PROCESSING]),
        )
    ).all()
    active_job_ids = [j.id for j in active_jobs]
    active_paid_payments: List[Payment] = []
    if active_job_ids:
        active_paid_payments = db.scalars(
            select(Payment).where(
                Payment.print_job_id.in_(active_job_ids),
                Payment.payment_status == PaymentStatus.SUCCESS,
            )
        ).all()

    if active_paid_payments and not force:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot delete shop with {len(active_paid_payments)} active QUEUED/PROCESSING paid job(s). "
                "Re-run with force=true to mark payments REFUND_PENDING and delete the shop."
            ),
        )

    refunded_payment_ids: List[str] = []
    refunded_total = Decimal("0.00")
    if active_paid_payments:
        for payment in active_paid_payments:
            payment.payment_status = PaymentStatus.REFUND_PENDING
            payment.shop_id = None
            payment.order_id = None
            payment.print_job_id = None
            refunded_payment_ids.append(str(payment.payment_id))
            refunded_total += payment.amount
        db.flush()

    shop_code = shop.shop_code
    shop_name = shop.name
    owner_id = shop.owner_id

    # Delete uploaded PDF files and QR image belonging to this shop
    items = db.scalars(select(PrintJobItem).where(PrintJobItem.shop_id == shop.id)).all()
    for item in items:
        p = Path(item.storage_path)
        if p.exists() and p.is_file():
            try:
                p.unlink()
            except OSError:
                pass
    qr = db.scalar(select(QRCode).where(QRCode.shop_id == shop.id))
    if qr:
        qp = Path(qr.image_path)
        if qp.exists() and qp.is_file():
            try:
                qp.unlink()
            except OSError:
                pass

    staff_user_ids = db.scalars(
        select(ShopStaff.user_id).where(ShopStaff.shop_id == shop.id)
    ).all()

    db.delete(shop)
    db.flush()

    for staff_uid in staff_user_ids:
        staff_user = db.scalar(select(User).where(User.id == staff_uid, User.role == UserRole.STAFF))
        if staff_user:
            db.delete(staff_user)

    other_shop = db.scalar(select(Shop).where(Shop.owner_id == owner_id))
    if not other_shop:
        owner_user = db.scalar(
            select(User).where(User.id == owner_id, User.role == UserRole.SHOP_OWNER)
        )
        if owner_user:
            db.delete(owner_user)

    record_audit(
        db,
        action="ADMIN_SHOP_DELETE",
        resource_type="shop",
        resource_id=str(shop_id),
        user_id=admin_user.id,
        metadata={
            "shop_code": shop_code,
            "name": shop_name,
            "forced": force,
            "refund_pending_count": len(refunded_payment_ids),
            "refund_pending_payment_ids": refunded_payment_ids,
            "refund_pending_total": str(refunded_total),
        },
    )
    db.commit()
    return {
        "message": f"Shop {shop_code} ({shop_name}) removed successfully.",
        "refund_pending_count": len(refunded_payment_ids),
    }


@router.get("/devices", response_model=List[AdminDeviceItem])
def list_all_devices(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Device, Shop)
        .join(Shop, Device.shop_id == Shop.id)
        .order_by(Device.created_at.desc())
    ).all()
    return [
        AdminDeviceItem(
            id=d.id,
            device_code=d.device_code,
            name=d.name,
            shop_id=s.id,
            shop_code=s.shop_code,
            shop_name=s.name,
            selected_printer=d.selected_printer,
            status=d.status,
            last_seen_at=d.last_seen_at,
            is_active=d.is_active,
        )
        for d, s in rows
    ]


@router.get("/errors", response_model=List[PrintJobDetailResponse])
def list_failed_or_manual_jobs(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    jobs = db.scalars(
        select(PrintJob)
        .where(PrintJob.status.in_((JobStatus.FAILED, JobStatus.NEEDS_MANUAL_CHECK)))
        .order_by(PrintJob.updated_at.desc())
        .limit(50)
    ).all()
    return [build_job_detail(db, job=j) for j in jobs]


@router.get("/audit-logs", response_model=List[AuditLogItemResponse])
def list_audit_logs(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    logs = db.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100)
    ).all()
    return [AuditLogItemResponse.model_validate(l) for l in logs]


@router.post("/retention/cleanup", response_model=RetentionCleanupResponse)
def run_retention_cleanup(
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    result = cleanup_expired_files(db)
    record_audit(
        db,
        action="ADMIN_RETENTION_CLEANUP",
        resource_type="print_job_item",
        user_id=admin_user.id,
        metadata=result.model_dump(),
    )
    db.commit()
    return result
