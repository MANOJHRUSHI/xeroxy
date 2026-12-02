from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "SmartPrint QR System"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    FRONTEND_BASE_URL: str = "http://localhost:5173"
    BACKEND_CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/smartprint"

    JWT_SECRET_KEY: str = "dev-change-this-jwt-secret-key-at-least-32-chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    UPLOAD_TOKEN_EXPIRE_MINUTES: int = 1440

    STORAGE_DIR: str = "./storage"
    MAX_PDF_SIZE_MB: int = 25
    FILE_RETENTION_HOURS: int = 24
    SPOOLER_AUTO_COMPLETE_MINUTES: int = 15

    RATE_LIMIT_ENABLED: bool = True

    PAYMENT_MODE: str = "DEMO"

    @field_validator("FRONTEND_BASE_URL")
    @classmethod
    def strip_trailing_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @property
    def cors_origins_list(self) -> List[str]:
        return [item.strip() for item in self.BACKEND_CORS_ORIGINS.split(",") if item.strip()]

    @property
    def storage_root(self) -> Path:
        raw = Path(self.STORAGE_DIR)
        if raw.is_absolute():
            return raw.resolve()
        backend_dir = Path(__file__).resolve().parents[2]
        return (backend_dir / raw).resolve()

    @property
    def uploads_dir(self) -> Path:
        return self.storage_root / "uploads"

    @property
    def qr_dir(self) -> Path:
        return self.storage_root / "qr_codes"

    @property
    def max_pdf_size_bytes(self) -> int:
        return self.MAX_PDF_SIZE_MB * 1024 * 1024

    @property
    def upload_token_expire_minutes(self) -> int:
        return max(self.UPLOAD_TOKEN_EXPIRE_MINUTES, self.FILE_RETENTION_HOURS * 60)


@lru_cache
def get_settings() -> Settings:
    return Settings()
