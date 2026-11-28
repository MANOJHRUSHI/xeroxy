from datetime import datetime, timezone
from typing import Optional
import uuid

import jwt
from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import bearer_scheme, get_current_user
from app.core.rate_limit import limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.user import RevokedToken, User
from app.schemas.auth import (
    ChangePasswordRequest,
    CustomerRegisterRequest,
    LoginRequest,
    LogoutRequest,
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


def _revoke_token_if_valid(db: Session, token: str, *, expected_type: str) -> Optional[uuid.UUID]:
    try:
        decoded = decode_token(token, expected_type=expected_type)
        jti = decoded.get("jti")
        user_id = uuid.UUID(decoded["sub"])
        exp_ts = decoded.get("exp")
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None

    if jti and not db.scalar(select(RevokedToken.jti).where(RevokedToken.jti == jti)):
        expires_at = (
            datetime.fromtimestamp(exp_ts, tz=timezone.utc)
            if isinstance(exp_ts, (int, float))
            else datetime.now(timezone.utc)
        )
        db.add(RevokedToken(jti=jti, user_id=user_id, expires_at=expires_at))
    return user_id


@router.post("/refresh", response_model=TokenResponse)
def refresh_endpoint(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
):
    try:
        decoded = decode_token(payload.refresh_token, expected_type="refresh")
        user_id = uuid.UUID(decoded["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    jti = decoded.get("jti")
    if not jti or db.scalar(select(RevokedToken.jti).where(RevokedToken.jti == jti)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked.",
        )

    user = db.scalar(select(User).where(User.id == user_id, User.is_active.is_(True)))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
        )

    if decoded.get("ver") != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been invalidated. Please log in again.",
        )

    shop = resolve_user_shop(db, user)
    return TokenResponse(
        access_token=create_access_token(
            str(user.id), user.role.value, str(shop.id) if shop else None, token_version=user.token_version
        ),
        refresh_token=create_refresh_token(str(user.id), token_version=user.token_version),
        user=build_user_response(db, user),
    )


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout_endpoint(
    request: Request,
    payload: Optional[LogoutRequest] = Body(default=None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    user_id: Optional[uuid.UUID] = None
    if credentials and credentials.scheme.lower() == "bearer":
        user_id = _revoke_token_if_valid(db, credentials.credentials, expected_type="access")
    if payload and payload.refresh_token:
        refresh_uid = _revoke_token_if_valid(db, payload.refresh_token, expected_type="refresh")
        user_id = user_id or refresh_uid

    if user_id is not None:
        record_audit(
            db,
            action="USER_LOGOUT",
            resource_type="user",
            resource_id=str(user_id),
            user_id=user_id,
            ip_address=request.client.host if request.client else None,
        )
    db.commit()
    return {"message": "Logged out successfully."}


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
    current_user.token_version += 1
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
