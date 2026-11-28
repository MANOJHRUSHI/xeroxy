import uuid

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rate_limit import limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    CustomerRegisterRequest,
    LoginRequest,
    RefreshRequest,
    ShopRegisterRequest,
    ShopRegistrationResponse,
    TokenResponse,
    UserResponse,
)
from app.services.audit_service import record_audit
from app.services.auth_service import (
    authenticate_user,
    build_user_response,
    register_customer,
    register_shop_owner,
    resolve_user_shop,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register-customer", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def register_customer_endpoint(
    request: Request,
    payload: CustomerRegisterRequest,
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    return register_customer(db, payload, ip_address=ip)


@router.post("/register-shop", response_model=ShopRegistrationResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def register_shop_endpoint(
    request: Request,
    payload: ShopRegisterRequest,
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    return register_shop_owner(db, payload, ip_address=ip)


@router.post("/login", response_model=TokenResponse)
@limiter.limit("30/minute")
def login_endpoint(
    request: Request,
    payload: LoginRequest,
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    return authenticate_user(db, payload.email, payload.password, ip_address=ip)


@router.post("/refresh", response_model=TokenResponse)
def refresh_endpoint(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
):
    from app.core.security import decode_token

    try:
        decoded = decode_token(payload.refresh_token, expected_type="refresh")
        user_id = uuid.UUID(decoded["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    user = db.scalar(select(User).where(User.id == user_id, User.is_active.is_(True)))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
        )

    shop = resolve_user_shop(db, user)
    return TokenResponse(
        access_token=create_access_token(str(user.id), user.role.value, str(shop.id) if shop else None),
        refresh_token=create_refresh_token(str(user.id)),
        user=build_user_response(db, user),
    )


@router.post("/change-password", status_code=status.HTTP_200_OK)
def change_password_endpoint(
    request: Request,
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    current_user.password_hash = hash_password(payload.new_password)
    record_audit(
        db,
        action="USER_CHANGE_PASSWORD",
        resource_type="user",
        resource_id=str(current_user.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"message": "Password updated successfully."}


@router.get("/me", response_model=UserResponse)
def me_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return build_user_response(db, current_user)
