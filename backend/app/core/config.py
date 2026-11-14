from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: SecretStr
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_issuer: str = "datn-api"
    jwt_audience: str = "datn-web"
    access_token_minutes: int = Field(default=15, ge=1, le=30)
    refresh_token_days: int = Field(default=7, ge=1, le=30)
    web_origin: str = "http://localhost:3000"
    cookie_secure: bool = True
    storage_endpoint: str = "minio:9000"
    storage_access_key: SecretStr
    storage_secret_key: SecretStr
    storage_bucket: str = "datn-private"
    storage_secure: bool = False
    scanner_host: str = "clamav"
    scanner_port: int = Field(default=3310, ge=1, le=65535)
    scanner_timeout_seconds: int = Field(default=60, ge=1, le=120)
    smtp_host: str = "mailpit"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_from: str = "no-reply@datn.local"
    smtp_security: str = "NONE"
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")

    @field_validator("database_url")
    @classmethod
    def postgres_only(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("DATABASE_URL phải dùng postgresql+psycopg://")
        return value

    @field_validator("web_origin")
    @classmethod
    def origin_only(cls, value: str) -> str:
        from urllib.parse import urlsplit

        url = urlsplit(value)
        if url.scheme not in {"http", "https"} or not url.netloc or url.path not in {"", "/"}:
            raise ValueError("WEB_ORIGIN phải là origin http/https")
        return value.rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
