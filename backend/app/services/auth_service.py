from typing import Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
)
from app.models.enums import SubscriptionStatus, UserRole
from app.models.shop import QRCode, Shop, ShopPricing, ShopStaff, Subscription
from app.models.user import User
from app.schemas.auth import (
    CustomerRegisterRequest,
    ShopRegisterRequest,
    ShopRegistrationResponse,
    TokenResponse,
    UserResponse,
)
from app.services.audit_service import record_audit
from app.services.qr_service import generate_shop_qr_png


def resolve_user_shop(db: Session, user: User) -> Optional[Shop]:
    """Return the Shop associated with a SHOP_OWNER or STAFF user."""
    if user.role == UserRole.SHOP_OWNER:
        return db.scalar(select(Shop).where(Shop.owner_id == user.id))
    if user.role == UserRole.STAFF:
        staff_row = db.scalar(
            select(ShopStaff).where(ShopStaff.user_id == user.id, ShopStaff.is_active.is_(True))
        )
        if staff_row:
            return db.scalar(select(Shop).where(Shop.id == staff_row.shop_id))
    return None


def build_user_response(db: Session, user: User) -> UserResponse:
    shop = resolve_user_shop(db, user)
    return UserResponse(
        id=user.id,
        email=user.email,
        mobile=user.mobile,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        shop_id=shop.id if shop else None,
        shop_code=shop.shop_code if shop else None,
        created_at=user.created_at,
    )


def _generate_next_shop_code(db: Session) -> str:
    existing_codes = db.scalars(select(Shop.shop_code)).all()
    max_num = 1000
    for code in existing_codes:
        if code.startswith("SHOP") and code[4:].isdigit():
            max_num = max(max_num, int(code[4:]))
    return f"SHOP{max_num + 1}"


def register_customer(db: Session, payload: CustomerRegisterRequest, ip_address: Optional[str] = None) -> TokenResponse:
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=payload.email.lower(),
        mobile=payload.mobile.strip(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=UserRole.CUSTOMER,
        is_active=True,
    )
    db.add(user)
    db.flush()

    record_audit(
        db,
        action="USER_REGISTER_CUSTOMER",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)

    access = create_access_token(str(user.id), user.role.value, token_version=user.token_version)
    refresh = create_refresh_token(str(user.id), token_version=user.token_version)
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        user=build_user_response(db, user),
    )


def register_shop_owner(
    db: Session, payload: ShopRegisterRequest, ip_address: Optional[str] = None
) -> ShopRegistrationResponse:
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=payload.email.lower(),
        mobile=payload.mobile.strip(),
        full_name=payload.owner_name.strip(),
        password_hash=hash_password(payload.password),
        role=UserRole.SHOP_OWNER,
        is_active=True,
    )
    db.add(user)
    db.flush()

    max_attempts = 5
    tried_codes: set[str] = set()
    shop: Optional[Shop] = None
    shop_code = ""
    for _ in range(max_attempts):
        candidate = _generate_next_shop_code(db)
        while candidate in tried_codes and candidate.startswith("SHOP") and candidate[4:].isdigit():
            candidate = f"SHOP{int(candidate[4:]) + 1}"
        tried_codes.add(candidate)

        candidate_shop = Shop(
            shop_code=candidate,
            owner_id=user.id,
            name=payload.shop_name.strip(),
            mobile=payload.mobile.strip(),
            email=payload.email.lower(),
            address=payload.address.strip(),
            is_active=True,
            supports_a3=payload.supports_a3,
            supports_color=payload.supports_color,
            supports_duplex=payload.supports_duplex,
        )
        try:
            with db.begin_nested():
                db.add(candidate_shop)
                db.flush()
            shop = candidate_shop
            shop_code = candidate
            break
        except IntegrityError:
            continue

    if shop is None:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to allocate a unique shop code right now. Please try again.",
        )

    pricing = ShopPricing(shop_id=shop.id)
    subscription = Subscription(
        shop_id=shop.id,
        plan_name="FREE_TRIAL",
        status=SubscriptionStatus.TRIAL,
    )
    target_url, qr_path = generate_shop_qr_png(shop_code)
    qr_record = QRCode(
        shop_id=shop.id,
        target_url=target_url,
        image_path=str(qr_path),
    )
    db.add_all([pricing, subscription, qr_record])

    record_audit(
        db,
        action="SHOP_REGISTER",
        resource_type="shop",
        resource_id=str(shop.id),
        user_id=user.id,
        shop_id=shop.id,
        ip_address=ip_address,
        metadata={"shop_code": shop_code},
    )
    db.commit()
    db.refresh(user)
    db.refresh(shop)

    access = create_access_token(
        str(user.id), user.role.value, str(shop.id), token_version=user.token_version
    )
    refresh = create_refresh_token(str(user.id), token_version=user.token_version)
    return ShopRegistrationResponse(
        access_token=access,
        refresh_token=refresh,
        user=build_user_response(db, user),
        shop_id=shop.id,
        shop_code=shop.shop_code,
        shop_name=shop.name,
        qr_target_url=target_url,
        qr_download_url=f"/api/v1/shops/{shop.shop_code}/qr",
    )


def authenticate_user(db: Session, email: str, password: str, ip_address: Optional[str] = None) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    shop = resolve_user_shop(db, user)
    if user.role == UserRole.STAFF:
        staff_row = db.scalar(select(ShopStaff).where(ShopStaff.user_id == user.id))
        if not staff_row or not staff_row.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Staff assignment is inactive.",
            )

    record_audit(
        db,
        action="USER_LOGIN",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        shop_id=shop.id if shop else None,
        ip_address=ip_address,
    )
    db.commit()

    access = create_access_token(
        str(user.id), user.role.value, str(shop.id) if shop else None, token_version=user.token_version
    )
    refresh = create_refresh_token(str(user.id), token_version=user.token_version)
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        user=build_user_response(db, user),
    )


def create_staff_account(
    db: Session,
    *,
    owner: User,
    shop: Shop,
    full_name: str,
    email: str,
    mobile: str,
    password: str,
    ip_address: Optional[str] = None,
) -> tuple[ShopStaff, User]:
    existing = db.scalar(select(User).where(User.email == email.lower()))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    staff_user = User(
        email=email.lower(),
        mobile=mobile.strip(),
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        role=UserRole.STAFF,
        is_active=True,
    )
    db.add(staff_user)
    db.flush()

    staff_link = ShopStaff(shop_id=shop.id, user_id=staff_user.id, is_active=True)
    db.add(staff_link)
    db.flush()

    record_audit(
        db,
        action="STAFF_CREATE",
        resource_type="shop_staff",
        resource_id=str(staff_link.id),
        user_id=owner.id,
        shop_id=shop.id,
        ip_address=ip_address,
        metadata={"staff_user_id": str(staff_user.id)},
    )
    db.commit()
    db.refresh(staff_user)
    db.refresh(staff_link)
    return staff_link, staff_user
