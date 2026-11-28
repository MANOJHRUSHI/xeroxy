from typing import List, Optional
import uuid

import jwt
from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_optional_user, require_roles
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core.security import create_upload_token, decode_token
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.job import Order, PrintJobItem
from app.models.shop import Shop, ShopPricing
from app.models.user import User
from app.schemas.customer import (
    PdfUploadResponse,
    PriceBreakdownResponse,
    PriceCalculationRequest,
)
from app.schemas.payment import CreateOrderRequest, CreateOrderResponse, OrderStatusResponse
from app.services.payment_service import ensure_upload_not_expired, fetch_order_status, get_payment_service
from app.services.pdf_service import validate_and_store_pdf
from app.services.pricing_service import calculate_item_price

router = APIRouter(prefix="/customer", tags=["Customer"])


def _get_active_shop_or_404(db: Session, shop_code: str) -> Shop:
    normalized = shop_code.strip().upper()
    shop = db.scalar(select(Shop).where(Shop.shop_code == normalized))
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    if not shop.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This shop is currently deactivated.",
        )
    return shop


def _verify_upload_access(
    *,
    db: Session,
    upload_id: uuid.UUID,
    upload_token: str,
    shop_code: str,
) -> PrintJobItem:
    try:
        decoded = decode_token(upload_token, expected_type="upload")
        if decoded.get("sub") != str(upload_id) or decoded.get("shop_code") != shop_code:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Upload token does not match the specified upload or shop.",
            )
    except HTTPException:
        raise
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired upload token.",
        ) from exc

    item = db.scalar(select(PrintJobItem).where(PrintJobItem.id == upload_id))
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Uploaded document not found.",
        )
    ensure_upload_not_expired(item)
    return item


@router.post("/shops/{shop_code}/upload-pdf", response_model=PdfUploadResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
async def upload_pdf(
    request: Request,
    shop_code: str,
    file: UploadFile = File(...),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    content_length_hdr = request.headers.get("content-length")
    if content_length_hdr:
        try:
            content_length = int(content_length_hdr)
        except ValueError:
            content_length = None
        # Allow small multipart framing overhead before rejecting strictly via streaming read.
        if content_length is not None and content_length > settings.max_pdf_size_bytes + 65536:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"PDF exceeds maximum allowed size of {settings.MAX_PDF_SIZE_MB} MB.",
            )

    shop = _get_active_shop_or_404(db, shop_code)
    pdf_info = await validate_and_store_pdf(file)

    item = PrintJobItem(
        shop_id=shop.id,
        original_filename=pdf_info.original_filename,
        stored_filename=pdf_info.stored_filename,
        storage_path=str(pdf_info.storage_path),
        file_size_bytes=pdf_info.file_size_bytes,
        sha256_hash=pdf_info.sha256_hash,
        total_pdf_pages=pdf_info.total_pages,
        page_range_spec="ALL",
        selected_page_count=pdf_info.total_pages,
        expires_at=pdf_info.expires_at,
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    token = create_upload_token(
        str(item.id),
        shop.shop_code,
        customer_id=str(current_user.id) if current_user else None,
    )
    return PdfUploadResponse(
        upload_id=item.id,
        upload_token=token,
        original_filename=item.original_filename,
        file_size_bytes=item.file_size_bytes,
        total_pdf_pages=item.total_pdf_pages,
        sha256_hash=item.sha256_hash,
        expires_at=item.expires_at,
    )


@router.post("/shops/{shop_code}/calculate-price", response_model=PriceBreakdownResponse)
def calculate_price(
    shop_code: str,
    payload: PriceCalculationRequest,
    db: Session = Depends(get_db),
):
    shop = _get_active_shop_or_404(db, shop_code)
    item = _verify_upload_access(
        db=db,
        upload_id=payload.upload_id,
        upload_token=payload.upload_token,
        shop_code=shop.shop_code,
    )
    if item.shop_id != shop.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Document does not belong to this shop.",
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

    # Persist latest validated quote configuration on draft item if not yet ordered
    if item.print_job_id is None:
        item.page_range_spec = payload.page_range_spec.strip()
        item.selected_page_count = selected_count
        item.color_mode = payload.color_mode
        item.duplex_mode = payload.duplex_mode
        item.paper_size = payload.paper_size
        item.copies = payload.copies
        item.calculated_price = breakdown.final_amount
        db.commit()

    return breakdown


@router.post("/shops/{shop_code}/orders", response_model=CreateOrderResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
def create_customer_order(
    request: Request,
    shop_code: str,
    payload: CreateOrderRequest,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    shop = _get_active_shop_or_404(db, shop_code)
    item = _verify_upload_access(
        db=db,
        upload_id=payload.upload_id,
        upload_token=payload.upload_token,
        shop_code=shop.shop_code,
    )
    service = get_payment_service()
    ip = request.client.host if request.client else None
    return service.create_order(
        db,
        shop=shop,
        item=item,
        payload=payload,
        customer=current_user,
        ip_address=ip,
    )


@router.get("/orders/{order_code}", response_model=OrderStatusResponse)
def get_customer_order_status(
    order_code: str,
    order_access_token: Optional[str] = Query(
        default=None,
        deprecated=True,
        description="Deprecated fallback; pass X-Order-Token or Authorization Bearer header instead.",
    ),
    x_order_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    bearer_order_token: Optional[str] = None
    if authorization and authorization.lower().startswith("bearer "):
        bearer_order_token = authorization.split(" ", 1)[1].strip() or None
    token = x_order_token or bearer_order_token or order_access_token
    return fetch_order_status(
        db,
        order_code=order_code,
        order_access_token=token,
        customer=current_user,
    )


@router.get("/my-orders", response_model=List[OrderStatusResponse])
def list_my_orders(
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
):
    orders = db.scalars(
        select(Order).where(Order.customer_id == current_user.id).order_by(Order.created_at.desc())
    ).all()
    return [
        fetch_order_status(db, order_code=o.order_code, order_access_token=None, customer=current_user)
        for o in orders
    ]
