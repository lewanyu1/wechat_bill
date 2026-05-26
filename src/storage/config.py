from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WECHAT_COLLECTOR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # API
    api_url: str = "http://localhost:8080/api/ingest/wechat-pay"
    api_key: str = ""

    # Polling
    poll_interval: int = 15
    batch_size: int = 5
    batch_window: int = 30

    # Retry
    retry_max_attempts: int = 5
    retry_base_delay: float = 1.0
    retry_max_delay: float = 30.0

    # Storage
    data_dir: Path = Path.home() / ".wechat-collector"
    cache_db: str = "cache.db"

    @property
    def cache_path(self) -> Path:
        return self.data_dir / self.cache_db


settings = Settings()
