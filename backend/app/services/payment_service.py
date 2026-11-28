from abc import ABC, abstractmethod
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import secrets
from typing import Optional
import uuid

import jwt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_order_access_token, decode_token
from app.models.enums import (
    ActorType,
    JobStatus,
    OrderStatus,
    PaymentMode,
    PaymentStatus,
)
from app.models.job import Order, PrintJob, PrintJobItem, PrintJobLog
from app.models.payment import Payment, PaymentEvent
from app.models.shop import Shop, ShopPricing
from app.models.user import User
from app.schemas.payment import (
    CreateOrderRequest,
    CreateOrderResponse,
    DemoPaymentActionResponse,
    DemoPaymentCancelRequest,
    DemoPaymentPayRequest,
    OrderItemSummary,
    OrderStatusResponse,
)
from app.services.audit_service import record_audit
from app.services.pricing_service import calculate_item_price


def _generate_code(prefix: str) -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    rand_part = secrets.token_hex(3).upper()
    return f"{prefix}-{date_part}-{rand_part}"


def ensure_upload_not_expired(item: PrintJobItem) -> None:
    """Reject orders/payments when an uploaded PDF has expired or its file was deleted."""
    now = datetime.now(timezone.utc)
    expires_at = item.expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    is_expired = expires_at is not None and expires_at <= now
    is_deleted = item.file_deleted_at is not None or not item.storage_path or not Path(item.storage_path).exists()
    if is_expired or is_deleted:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Uploaded file has expired or been deleted. Please re-upload your PDF.",
        )


class BasePaymentService(ABC):
    """Abstract payment provider interface so real gateways (e.g., Razorpay) can plug in later."""

    @abstractmethod
    def create_order(
        self,
        db: Session,
        *,
        shop: Shop,
        item: PrintJobItem,
        payload: CreateOrderRequest,
        customer: Optional[User],
        ip_address: Optional[str] = None,
    ) -> CreateOrderResponse:
        raise NotImplementedError

    @abstractmethod
    def confirm_payment(
        self,
        db: Session,
        *,
        payload: DemoPaymentPayRequest,
        customer: Optional[User],
        ip_address: Optional[str] = None,
    ) -> DemoPaymentActionResponse:
        raise NotImplementedError

    @abstractmethod
    def cancel_payment(
        self,
        db: Session,
        *,
        payload: DemoPaymentCancelRequest,
        customer: Optional[User],
        ip_address: Optional[str] = None,
    ) -> DemoPaymentActionResponse:
        raise NotImplementedError


def _authorize_order_access(
    *,
    order: Order,
    order_access_token: Optional[str],
    customer: Optional[User],
) -> None:
    if customer and order.customer_id and order.customer_id == customer.id:
        return
    if order_access_token:
        try:
            decoded = decode_token(order_access_token, expected_type="order_access")
            if decoded.get("sub") == order.order_code:
                return
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired order access token.",
            ) from exc

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access this order.",
    )


class DemoPaymentService(BasePaymentService):
    """Simulated demo payment processor for prototype testing (no real money or gateway calls)."""

    def create_order(
        self,
        db: Session,
        *,
        shop: Shop,
        item: PrintJobItem,
        payload: CreateOrderRequest,
        customer: Optional[User],
        ip_address: Optional[str] = None,
    ) -> CreateOrderResponse:
        if item.shop_id != shop.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Document does not belong to this shop.",
            )
        ensure_upload_not_expired(item)
        if item.print_job_id is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This uploaded document has already been queued for printing.",
            )
        if item.order_id is not None:
            existing_order = db.scalar(select(Order).where(Order.id == item.order_id))
            if existing_order and existing_order.status in (OrderStatus.PENDING_PAYMENT, OrderStatus.PAID):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An active or paid order already exists for this uploaded document.",
                )

        pricing = db.scalar(select(ShopPricing).where(ShopPricing.shop_id == shop.id))
        if not pricing:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Shop pricing configuration is missing.",
            )

        breakdown, selected_count = calculate_item_price(
            upload_id=item.id,
            shop=shop,
            pricing=pricing,
            total_pdf_pages=item.total_pdf_pages,
            page_range_spec=payload.page_range_spec,
            color_mode=payload.color_mode,
            duplex_mode=payload.duplex_mode,
            paper_size=payload.paper_size,
            copies=payload.copies,
        )

        # Persist authoritative print options & server-calculated price on item
        item.page_range_spec = payload.page_range_spec.strip()
        item.selected_page_count = selected_count
        item.color_mode = payload.color_mode
        item.duplex_mode = payload.duplex_mode
        item.paper_size = payload.paper_size
        item.copies = payload.copies
        item.calculated_price = breakdown.final_amount

        order = Order(
            order_code=_generate_code("ORD"),
            shop_id=shop.id,
            customer_id=customer.id if customer else None,
            print_job_id=None,
            status=OrderStatus.PENDING_PAYMENT,
            total_amount=breakdown.final_amount,
            currency=breakdown.currency,
        )
        db.add(order)
        db.flush()

        item.order_id = order.id

        payment = Payment(
            order_id=order.id,
            print_job_id=None,
            shop_id=shop.id,
            transaction_id=None,
            payment_method="DEMO_GATEWAY",
            payment_status=PaymentStatus.PENDING,
            amount=order.total_amount,
            currency=order.currency,
            payment_mode=PaymentMode.DEMO,
        )
        db.add(payment)
        db.flush()

        record_audit(
            db,
            action="DEMO_ORDER_CREATE",
            resource_type="order",
            resource_id=str(order.id),
            user_id=customer.id if customer else None,
            shop_id=shop.id,
            ip_address=ip_address,
            metadata={"order_code": order.order_code, "amount": str(order.total_amount), "payment_mode": "DEMO"},
        )
        db.commit()
        db.refresh(order)
        db.refresh(payment)

        return CreateOrderResponse(
            order_id=order.id,
            order_code=order.order_code,
            order_status=order.status,
            order_access_token=create_order_access_token(order.order_code),
            payment_id=payment.payment_id,
            payment_status=payment.payment_status,
            payment_mode=payment.payment_mode,
            amount=payment.amount,
            currency=payment.currency,
            shop_code=shop.shop_code,
            shop_name=shop.name,
        )

    def confirm_payment(
        self,
        db: Session,
        *,
        payload: DemoPaymentPayRequest,
        customer: Optional[User],
        ip_address: Optional[str] = None,
    ) -> DemoPaymentActionResponse:
        order = db.scalar(
            select(Order)
            .where(Order.order_code == payload.order_code.strip().upper())
            .with_for_update()
        )
        if not order:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

        _authorize_order_access(
            order=order,
            order_access_token=payload.order_access_token,
            customer=customer,
        )

        if order.status == OrderStatus.PAID or order.print_job_id is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Payment already completed for this order. Duplicate print jobs are not permitted.",
            )
        if order.status in (OrderStatus.CANCELLED, OrderStatus.FAILED):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Order is already {order.status.value} and cannot be paid.",
            )

        shop = db.scalar(select(Shop).where(Shop.id == order.shop_id))
        if not shop or not shop.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Shop is currently inactive and cannot accept payments.",
            )

        payment = db.scalar(
            select(Payment)
            .where(Payment.order_id == order.id)
            .order_by(Payment.created_at.desc())
            .with_for_update()
        )
        if not payment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment record not found.")
        if payment.payment_status == PaymentStatus.SUCCESS:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Payment has already succeeded.",
            )

        items = db.scalars(select(PrintJobItem).where(PrintJobItem.order_id == order.id)).all()
        if not items:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Order contains no printable PDF items.",
            )
        pricing = db.scalar(select(ShopPricing).where(ShopPricing.shop_id == shop.id))
        if not pricing:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Shop pricing configuration is missing.",
            )

        # Re-validate total amount from authoritative backend pricing
        recomputed_total = Decimal("0.00")
        for item in items:
            ensure_upload_not_expired(item)
            breakdown, _ = calculate_item_price(
                upload_id=item.id,
                shop=shop,
                pricing=pricing,
                total_pdf_pages=item.total_pdf_pages,
                page_range_spec=item.page_range_spec,
                color_mode=item.color_mode,
                duplex_mode=item.duplex_mode,
                paper_size=item.paper_size,
                copies=item.copies,
            )
            recomputed_total += breakdown.final_amount

        if recomputed_total != order.total_amount or payment.amount != order.total_amount:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Order amount mismatch detected. Please recalculate your quote.",
            )
        if payload.expected_amount is not None and payload.expected_amount != order.total_amount:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Submitted payment amount does not match authoritative order total.",
            )

        now = datetime.now(timezone.utc)
        txn_id = f"DEMO-TXN-{uuid.uuid4().hex[:12].upper()}"

        if payload.simulate_outcome == "FAILED":
            payment.transaction_id = txn_id
            payment.payment_method = payload.payment_method
            payment.payment_status = PaymentStatus.FAILED
            order.status = OrderStatus.FAILED

            db.add(
                PaymentEvent(
                    payment_id=payment.payment_id,
                    event_id=f"demo_fail_{txn_id}",
                    event_type="demo.payment.failed",
                    signature_valid=True,
                    payload_sanitized_json={
                        "order_code": order.order_code,
                        "transaction_id": txn_id,
                        "payment_mode": "DEMO",
                        "outcome": "FAILED",
                    },
                )
            )
            record_audit(
                db,
                action="DEMO_PAYMENT_FAILED",
                resource_type="payment",
                resource_id=str(payment.payment_id),
                user_id=customer.id if customer else None,
                shop_id=shop.id,
                ip_address=ip_address,
                metadata={"order_code": order.order_code, "transaction_id": txn_id},
            )
            db.commit()
            db.refresh(payment)
            db.refresh(order)
            return DemoPaymentActionResponse(
                payment_id=payment.payment_id,
                order_id=order.id,
                order_code=order.order_code,
                order_status=order.status,
                transaction_id=payment.transaction_id,
                payment_method=payment.payment_method,
                payment_status=payment.payment_status,
                payment_mode=payment.payment_mode,
                amount=payment.amount,
                currency=payment.currency,
                print_job_created=False,
                message="Demo payment failed. No print job was created.",
            )

        # SUCCESS: update payment -> create print job -> move to QUEUED
        payment.transaction_id = txn_id
        payment.payment_method = payload.payment_method
        payment.payment_status = PaymentStatus.SUCCESS
        payment.verified_at = now
        order.status = OrderStatus.PAID

        print_job = PrintJob(
            job_code=_generate_code("JOB"),
            shop_id=order.shop_id,
            customer_id=order.customer_id,
            status=JobStatus.QUEUED,
            total_amount=order.total_amount,
            currency=order.currency,
        )
        db.add(print_job)
        db.flush()

        order.print_job_id = print_job.id
        payment.print_job_id = print_job.id
        for item in items:
            item.print_job_id = print_job.id

        db.add(
            PrintJobLog(
                print_job_id=print_job.id,
                actor_type=ActorType.CUSTOMER if customer else ActorType.SYSTEM,
                actor_id=str(customer.id) if customer else order.order_code,
                previous_status=JobStatus.PAID.value,
                new_status=JobStatus.QUEUED.value,
                message=f"Demo payment successful (txn={txn_id}, mode=DEMO). Job entered print queue.",
            )
        )
        db.add(
            PaymentEvent(
                payment_id=payment.payment_id,
                event_id=f"demo_success_{txn_id}",
                event_type="demo.payment.success",
                signature_valid=True,
                payload_sanitized_json={
                    "order_code": order.order_code,
                    "job_code": print_job.job_code,
                    "transaction_id": txn_id,
                    "payment_mode": "DEMO",
                    "amount": str(payment.amount),
                },
            )
        )
        record_audit(
            db,
            action="DEMO_PAYMENT_SUCCESS",
            resource_type="payment",
            resource_id=str(payment.payment_id),
            user_id=customer.id if customer else None,
            shop_id=shop.id,
            ip_address=ip_address,
            metadata={
                "order_code": order.order_code,
                "job_code": print_job.job_code,
                "transaction_id": txn_id,
            },
        )
        db.commit()
        db.refresh(payment)
        db.refresh(order)
        db.refresh(print_job)

        return DemoPaymentActionResponse(
            payment_id=payment.payment_id,
            order_id=order.id,
            order_code=order.order_code,
            order_status=order.status,
            transaction_id=payment.transaction_id,
            payment_method=payment.payment_method,
            payment_status=payment.payment_status,
            payment_mode=payment.payment_mode,
            amount=payment.amount,
            currency=payment.currency,
            print_job_created=True,
            job_id=print_job.id,
            job_code=print_job.job_code,
            job_status=print_job.status,
            message="Demo Payment Successful. Print job has been queued.",
        )

    def cancel_payment(
        self,
        db: Session,
        *,
        payload: DemoPaymentCancelRequest,
        customer: Optional[User],
        ip_address: Optional[str] = None,
    ) -> DemoPaymentActionResponse:
        order = db.scalar(
            select(Order)
            .where(Order.order_code == payload.order_code.strip().upper())
            .with_for_update()
        )
        if not order:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

        _authorize_order_access(
            order=order,
            order_access_token=payload.order_access_token,
            customer=customer,
        )

        if order.status == OrderStatus.PAID or order.print_job_id is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot cancel an order that has already been paid and queued.",
            )

        payment = db.scalar(
            select(Payment)
            .where(Payment.order_id == order.id)
            .order_by(Payment.created_at.desc())
            .with_for_update()
        )
        if not payment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment record not found.")

        if order.status == OrderStatus.CANCELLED:
            return DemoPaymentActionResponse(
                payment_id=payment.payment_id,
                order_id=order.id,
                order_code=order.order_code,
                order_status=order.status,
                transaction_id=payment.transaction_id,
                payment_method=payment.payment_method,
                payment_status=payment.payment_status,
                payment_mode=payment.payment_mode,
                amount=payment.amount,
                currency=payment.currency,
                print_job_created=False,
                message="Order is already cancelled.",
            )

        payment.payment_status = PaymentStatus.CANCELLED
        order.status = OrderStatus.CANCELLED
        cancel_event_id = f"demo_cancel_{order.order_code}_{uuid.uuid4().hex[:8]}"

        db.add(
            PaymentEvent(
                payment_id=payment.payment_id,
                event_id=cancel_event_id,
                event_type="demo.payment.cancelled",
                signature_valid=True,
                payload_sanitized_json={
                    "order_code": order.order_code,
                    "reason": payload.reason,
                    "payment_mode": "DEMO",
                },
            )
        )
        record_audit(
            db,
            action="DEMO_PAYMENT_CANCELLED",
            resource_type="order",
            resource_id=str(order.id),
            user_id=customer.id if customer else None,
            shop_id=order.shop_id,
            ip_address=ip_address,
            metadata={"order_code": order.order_code, "reason": payload.reason},
        )
        db.commit()
        db.refresh(payment)
        db.refresh(order)

        return DemoPaymentActionResponse(
            payment_id=payment.payment_id,
            order_id=order.id,
            order_code=order.order_code,
            order_status=order.status,
            transaction_id=payment.transaction_id,
            payment_method=payment.payment_method,
            payment_status=payment.payment_status,
            payment_mode=payment.payment_mode,
            amount=payment.amount,
            currency=payment.currency,
            print_job_created=False,
            message="Order and demo payment cancelled. No print job was created.",
        )


def get_payment_service() -> BasePaymentService:
    """Factory returning the configured payment service (currently DemoPaymentService)."""
    return DemoPaymentService()


def fetch_order_status(
    db: Session,
    *,
    order_code: str,
    order_access_token: Optional[str],
    customer: Optional[User],
) -> OrderStatusResponse:
    order = db.scalar(select(Order).where(Order.order_code == order_code.strip().upper()))
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    _authorize_order_access(
        order=order,
        order_access_token=order_access_token,
        customer=customer,
    )

    shop = db.scalar(select(Shop).where(Shop.id == order.shop_id))
    payment = db.scalar(
        select(Payment).where(Payment.order_id == order.id).order_by(Payment.created_at.desc())
    )
    if not payment or not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order payment details not found.")

    print_job = (
        db.scalar(select(PrintJob).where(PrintJob.id == order.print_job_id))
        if order.print_job_id
        else None
    )
    items = db.scalars(select(PrintJobItem).where(PrintJobItem.order_id == order.id)).all()

    return OrderStatusResponse(
        order_id=order.id,
        order_code=order.order_code,
        order_status=order.status,
        shop_code=shop.shop_code,
        amount=order.total_amount,
        currency=order.currency,
        payment_id=payment.payment_id,
        payment_status=payment.payment_status,
        payment_mode=payment.payment_mode,
        payment_method=payment.payment_method,
        transaction_id=payment.transaction_id,
        print_job_created=print_job is not None,
        job_id=print_job.id if print_job else None,
        job_code=print_job.job_code if print_job else None,
        job_status=print_job.status if print_job else None,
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
        created_at=order.created_at,
        updated_at=order.updated_at,
    )
