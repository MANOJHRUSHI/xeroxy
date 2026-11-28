import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field
import yaml


class AgentConfig(BaseModel):
    backend_url: str = Field(..., min_length=8)
    device_code: str = Field(..., min_length=3)
    device_token: str = Field(..., min_length=8)
    default_printer: Optional[str] = None
    poll_interval_seconds: int = Field(default=5, ge=1, le=300)
    heartbeat_interval_seconds: int = Field(default=30, ge=5, le=600)
    spooler_poll_interval_seconds: float = Field(default=2.0, ge=0.1, le=60.0)
    spooler_completion_timeout_seconds: float = Field(default=120.0, ge=1.0, le=3600.0)
    download_dir: Path = Path("./downloads")
    log_dir: Path = Path("./logs")
    simulated_output_dir: Path = Path("./simulated_prints")
    test_mode: bool = False
    verify_tls: bool = True
    render_dpi: int = Field(default=300, ge=72, le=600)

    def resolved_backend_url(self) -> str:
        return self.backend_url.rstrip("/")

    def ensure_directories(self) -> None:
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        if self.test_mode:
            self.simulated_output_dir.mkdir(parents=True, exist_ok=True)


def load_config(config_path: Path, test_mode_override: Optional[bool] = None) -> AgentConfig:
    """Load YAML configuration and apply optional environment/CLI overrides."""
    raw = {}
    if config_path.exists():
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    env_overrides = {
        "backend_url": os.getenv("SMARTPRINT_BACKEND_URL"),
        "device_code": os.getenv("SMARTPRINT_DEVICE_CODE"),
        "device_token": os.getenv("SMARTPRINT_DEVICE_TOKEN"),
        "default_printer": os.getenv("SMARTPRINT_DEFAULT_PRINTER"),
    }
    for key, val in env_overrides.items():
        if val:
            raw[key] = val

    if test_mode_override is not None:
        raw["test_mode"] = test_mode_override

    cfg = AgentConfig(**raw)
    cfg.ensure_directories()
    return cfg


def configure_agent_logging(log_dir: Path) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("smartprint.agent")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    file_handler = RotatingFileHandler(
        log_dir / "print_agent.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)

    logger.addHandler(console)
    logger.addHandler(file_handler)
    return logger
