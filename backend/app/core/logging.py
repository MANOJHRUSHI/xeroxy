import logging
import re
import sys
from typing import Any

_SENSITIVE_QUERY_RE = re.compile(r"([?&](?:order_access_token|download_token)=)([^&\s\"']+)")


def redact_sensitive_query_tokens(value: str) -> str:
    return _SENSITIVE_QUERY_RE.sub(r"\1[REDACTED]", value)


class RedactTokenQueryFilter(logging.Filter):
    """Strip sensitive access tokens from URL query strings in access/HTTP logs."""

    @staticmethod
    def _redact_arg(arg: Any) -> Any:
        if isinstance(arg, str):
            return redact_sensitive_query_tokens(arg)
        if not isinstance(arg, (int, float, bool)) and arg is not None:
            as_str = str(arg)
            if "order_access_token=" in as_str or "download_token=" in as_str:
                return redact_sensitive_query_tokens(as_str)
        return arg

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_query_tokens(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(self._redact_arg(arg) for arg in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: self._redact_arg(v) for k, v in record.args.items()}
        return True


def configure_logging(debug: bool = False) -> None:
    """Configure application logging without leaking secrets or document contents."""
    level = logging.DEBUG if debug else logging.INFO
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    redact_filter = RedactTokenQueryFilter()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    handler.addFilter(redact_filter)

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(handler)

    for logger_name in ("uvicorn.access", "uvicorn.error", "uvicorn", "httpx", "httpx._client"):
        target_logger = logging.getLogger(logger_name)
        target_logger.filters = [
            f for f in target_logger.filters if not isinstance(f, RedactTokenQueryFilter)
        ]
        target_logger.addFilter(redact_filter)
