from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class Settings(BaseSettings):
    """App settings, read from the environment / .env. Missing secrets fail at startup."""

    APP_NAME: str = "PropPilot AI"
    DEBUG: bool = False
    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:5173"]

    # Either set DATABASE_URL (e.g. on Render) or the DB_* parts below.
    DATABASE_URL: str | None = None
    DB_HOST: str = "localhost"
    DB_PORT: int = 5433
    DB_USER: str = "postgres"
    DB_PASSWORD: SecretStr = SecretStr("postgres")
    DB_NAME: str = "proppilot"
    DB_SCHEMA: str = "proppilot"

    JWT_SECRET: SecretStr = Field(min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_MINUTES: int = 30

    # Embeddings ("tei" for local Docker TEI, "gemini" for Render/cloud without TEI)
    EMBEDDINGS_PROVIDER: Literal["tei", "gemini"] = "tei"
    EMBEDDINGS_URL: str = "http://127.0.0.1:8090"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"

    # LLM (Google Gemini)
    GEMINI_API_KEY: SecretStr = SecretStr("")
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # SMTP Email (Follow-up automation; disabled by default for safe local runs)
    SMTP_ENABLED: bool = False
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: SecretStr = SecretStr("")
    SMTP_FROM_EMAIL: str = "noreply@proppilot.ai"
    SMTP_USE_TLS: bool = True

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    @property
    def database_url(self) -> URL:
        if self.DATABASE_URL:
            # Hosts hand out postgres:// URLs with libpq params (sslmode, channel_binding);
            # asyncpg expects postgresql+asyncpg and `ssl` instead of `sslmode`.
            url = make_url(self.DATABASE_URL).set(drivername="postgresql+asyncpg")
            query = dict(url.query)
            query.pop("channel_binding", None)
            sslmode = query.pop("sslmode", None)
            if sslmode and sslmode != "disable":
                query.setdefault("ssl", "require")
            return url.set(query=query)
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.DB_USER,
            password=self.DB_PASSWORD.get_secret_value(),
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
