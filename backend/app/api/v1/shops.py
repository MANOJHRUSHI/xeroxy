from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.shop import QRCode, Shop, ShopPricing
from app.schemas.shop import PricingResponse, PublicShopResponse
from app.services.qr_service import build_shop_customer_url, generate_shop_qr_png

router = APIRouter(prefix="/shops", tags=["Shops & QR"])


@router.get("/public/{shop_code}", response_model=PublicShopResponse)
def get_public_shop(shop_code: str, db: Session = Depends(get_db)):
    normalized_code = shop_code.strip().upper()
    shop = db.scalar(select(Shop).where(Shop.shop_code == normalized_code))
    if not shop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shop not found.",
        )
    pricing = db.scalar(select(ShopPricing).where(ShopPricing.shop_id == shop.id))
    if not pricing:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Shop pricing configuration is missing.",
        )

    return PublicShopResponse(
        id=shop.id,
        shop_code=shop.shop_code,
        name=shop.name,
        address=shop.address,
        is_active=shop.is_active,
        supports_a3=shop.supports_a3,
        supports_color=shop.supports_color,
        supports_duplex=shop.supports_duplex,
        pricing=PricingResponse.model_validate(pricing),
    )


@router.get("/{shop_code}/qr")
def download_shop_qr(shop_code: str, db: Session = Depends(get_db)):
    normalized_code = shop_code.strip().upper()
    shop = db.scalar(select(Shop).where(Shop.shop_code == normalized_code))
    if not shop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shop not found.",
        )

    qr_record = db.scalar(select(QRCode).where(QRCode.shop_id == shop.id))
    qr_path = Path(qr_record.image_path) if qr_record else None
    expected_url = build_shop_customer_url(shop.shop_code)
    if (
        not qr_record
        or qr_record.target_url != expected_url
        or not qr_path
        or not qr_path.exists()
    ):
        target_url, new_path = generate_shop_qr_png(shop.shop_code)
        if qr_record:
            qr_record.target_url = target_url
            qr_record.image_path = str(new_path)
        else:
            qr_record = QRCode(shop_id=shop.id, target_url=target_url, image_path=str(new_path))
            db.add(qr_record)
        db.commit()
        qr_path = new_path

    return FileResponse(
        path=str(qr_path),
        media_type="image/png",
        filename=f"{shop.shop_code}_qr.png",
    )
