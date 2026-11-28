from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings


def _is_enabled() -> bool:
    return get_settings().RATE_LIMIT_ENABLED


limiter = Limiter(key_func=get_remote_address, enabled=_is_enabled())
