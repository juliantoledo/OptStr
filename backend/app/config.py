import logging

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    # Check repo root first (running from backend/), then CWD fallback.
    # The api Docker container always has DATABASE_URL injected by docker-compose.
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://optstr:optstr@localhost:5432/optstr"
    secret_key: str = "changeme"
    google_client_id: str = ""
    google_client_secret: str = ""
    frontend_url: str = "http://localhost:80"
    google_redirect_uri: str = "http://localhost:80/api/auth/callback"

    market_data_ttl_seconds: int = 300
    # APScheduler — quote refresh runs on this interval (seconds)
    quote_refresh_interval_seconds: int = 300
    # APScheduler — expiration sweep runs daily at this UTC hour (0–23)
    expiry_sweep_hour: int = 2

    # Set to true in production so session cookies carry the Secure flag
    cookie_secure: bool = False

    @field_validator("secret_key")
    @classmethod
    def secret_key_not_default(cls, v: str) -> str:
        if v == "changeme":
            logger.warning(
                "SECRET_KEY is set to the default value 'changeme'. "
                "Generate a strong random key for any non-development deployment."
            )
        return v

    @model_validator(mode="after")
    def warn_missing_oauth(self) -> "Settings":
        if not self.google_client_id or not self.google_client_secret:
            logger.warning(
                "GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET are not configured. "
                "Google OAuth login will not work until both are set."
            )
        return self


settings = Settings()
