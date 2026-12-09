from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_env: Literal["development", "production"]
    pg_user: str
    pg_password: SecretStr
    pg_db: str
    pg_port: int
    pg_host: str
    allowed_origins: list[str]
    allow_insecure_cookies: bool
    session_ttl_seconds: int
    is_register_disable: bool
    telegram_bot_token: SecretStr | None = None
    telegram_proxy_url: SecretStr | None = None
    web_revalidate_url: str | None = None
    web_revalidate_secret: SecretStr | None = None
    s3_endpoint_url: str
    s3_public_url: str | None = None
    s3_access_key_id: SecretStr
    s3_secret_access_key: SecretStr
    s3_public_bucket: str
    s3_private_bucket: str

    @field_validator("web_revalidate_url", "web_revalidate_secret", "s3_public_url", mode="before")
    @classmethod
    def blank_optional_as_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def validate_security(self):
        if self.app_env == "production":
            if self.allow_insecure_cookies:
                raise ValueError("Insecure cookies are forbidden in production")
            if not self.allowed_origins:
                raise ValueError("Production requires explicit ALLOWED_ORIGINS")
        if self.session_ttl_seconds <= 0:
            raise ValueError("Session TTL must be positive")
        if self.s3_public_bucket == self.s3_private_bucket:
            raise ValueError("Public and private buckets must differ")
        return self

    def public_url(self, object_key: str) -> str:
        base = (self.s3_public_url or self.s3_endpoint_url).rstrip("/")
        return f"{base}/{self.s3_public_bucket}/{object_key}"

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.pg_user,
            password=self.pg_password.get_secret_value(),
            host=self.pg_host,
            port=self.pg_port,
            database=self.pg_db,
        )

    @property
    def cookie_name(self) -> str:
        return "session" if self.allow_insecure_cookies else "__Host-session"


@lru_cache
def get_settings() -> Settings:
    return Settings()
