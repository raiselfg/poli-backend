import pytest

from app.core.config import get_settings

SETTINGS_ENV_VARS = (
    "APP_ENV",
    "PG_USER",
    "PG_PASSWORD",
    "PG_DB",
    "PG_PORT",
    "PG_HOST",
    "ALLOWED_ORIGINS",
    "ALLOW_INSECURE_COOKIES",
    "SESSION_TTL_SECONDS",
    "IS_REGISTER_DISABLE",
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_PROXY_URL",
    "WEB_REVALIDATE_URL",
    "WEB_REVALIDATE_SECRET",
    "S3_ENDPOINT_URL",
    "S3_PUBLIC_URL",
    "S3_ACCESS_KEY_ID",
    "S3_SECRET_ACCESS_KEY",
    "S3_PUBLIC_BUCKET",
    "S3_PRIVATE_BUCKET",
)


@pytest.fixture(autouse=True)
def clean_settings_env(monkeypatch):
    """Keep Settings construction hermetic: tests pass every field explicitly."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
