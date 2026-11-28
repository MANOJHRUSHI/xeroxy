from typing import Dict


def build_device_auth_headers(device_code: str, device_token: str) -> Dict[str, str]:
    """Return device authentication headers without exposing tokens in logs."""
    return {
        "X-Device-Code": device_code,
        "X-Device-Token": device_token,
    }
