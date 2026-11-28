from typing import Optional

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_optional_user
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models.user import User
from app.schemas.payment import (
    DemoPaymentActionResponse,
    DemoPaymentCancelRequest,
    DemoPaymentPayRequest,
)
from app.services.payment_service import get_payment_service

router = APIRouter(prefix="/payments", tags=["Demo Payments"])


@router.post("/demo/pay", response_model=DemoPaymentActionResponse)
@limiter.limit("30/minute")
def demo_pay_endpoint(
    request: Request,
    payload: DemoPaymentPayRequest,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    service = get_payment_service()
    ip = request.client.host if request.client else None
    return service.confirm_payment(db, payload=payload, customer=current_user, ip_address=ip)


@router.post("/demo/cancel", response_model=DemoPaymentActionResponse)
@limiter.limit("30/minute")
def demo_cancel_endpoint(
    request: Request,
    payload: DemoPaymentCancelRequest,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    service = get_payment_service()
    ip = request.client.host if request.client else None
    return service.cancel_payment(db, payload=payload, customer=current_user, ip_address=ip)
