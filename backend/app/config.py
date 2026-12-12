from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class Settings(BaseSettings):
    database_url: str = ""
    postgres_password: str = "local-dev-password"
    database_host: str = "localhost"
    database_port: int = 5432
    database_user: str = "talentlens"
    database_name: str = "talentlens"
    redis_url: str = "redis://localhost:6379/0"
    upload_dir: str = "./data/uploads"
    organization_id: str = "northstar-labs"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    max_upload_mb: int = 10
    match_threshold: int = 85
    cors_origins: str = "http://localhost:5173"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host.strip() and self.smtp_from_email.strip())

    @property
    def sqlalchemy_database_url(self) -> str | URL:
        if self.database_url.strip():
            external_url = make_url(self.database_url.strip())
            return external_url.set(drivername="postgresql+psycopg")
        # Safely quotes punctuation in passwords before building a PostgreSQL URL.
        return URL.create(
            "postgresql+psycopg",
            username=self.database_user,
            password=self.postgres_password,
            host=self.database_host,
            port=self.database_port,
            database=self.database_name,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
