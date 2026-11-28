from typing import Callable, Optional
import uuid

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_token, verify_device_token
from app.db.session import get_db
from app.models.device import Device
from app.models.enums import UserRole
from app.models.shop import Shop, ShopStaff
from app.models.user import RevokedToken, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )

    try:
        payload = decode_token(credentials.credentials, expected_type="access")
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        ) from exc

    user = db.scalar(select(User).where(User.id == user_id))
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )

    if payload.get("ver") != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been invalidated. Please log in again.",
        )

    jti = payload.get("jti")
    if jti and db.scalar(select(RevokedToken.jti).where(RevokedToken.jti == jti)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked.",
        )

    if user.role == UserRole.STAFF:
        staff_link = db.scalar(
            select(ShopStaff).where(ShopStaff.user_id == user.id, ShopStaff.is_active.is_(True))
        )
        if not staff_link:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Staff assignment is inactive.",
            )

    return user


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    if not credentials:
        return None
    try:
        return get_current_user(credentials=credentials, db=db)
    except HTTPException:
        return None


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this resource.",
            )
        return current_user

    return dependency


def get_current_shop(
    current_user: User = Depends(require_roles(UserRole.SHOP_OWNER, UserRole.STAFF)),
    db: Session = Depends(get_db),
) -> Shop:
    if current_user.role == UserRole.SHOP_OWNER:
        shop = db.scalar(select(Shop).where(Shop.owner_id == current_user.id))
    else:
        staff_link = db.scalar(
            select(ShopStaff).where(
                ShopStaff.user_id == current_user.id,
                ShopStaff.is_active.is_(True),
            )
        )
        shop = db.scalar(select(Shop).where(Shop.id == staff_link.shop_id)) if staff_link else None

    if not shop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated shop not found.",
        )
    return shop


def get_current_device(
    x_device_code: Optional[str] = Header(default=None),
    x_device_token: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Device:
    if not x_device_code or not x_device_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Device authentication headers (X-Device-Code, X-Device-Token) are required.",
        )

    device = db.scalar(select(Device).where(Device.device_code == x_device_code.strip().upper()))
    if not device or not device.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Device not found or deactivated.",
        )

    if not verify_device_token(x_device_token, device.token_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid device authentication token.",
        )

    shop = db.scalar(select(Shop).where(Shop.id == device.shop_id))
    if not shop or not shop.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Associated shop is inactive.",
        )

    return device
