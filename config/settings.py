import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


ENV_FILE = os.getenv("APP_ENV_FILE", ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    telegram_bot_token: str = Field(alias="TELEGRAM_BOT_TOKEN")
    telegram_api_id: int = Field(alias="TELEGRAM_API_ID")
    telegram_api_hash: str = Field(alias="TELEGRAM_API_HASH")
    telethon_session_name: str = Field(default="dj_ai_bot", alias="TELETHON_SESSION_NAME")

    database_url: str = Field(alias="DATABASE_URL")
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    source_chat: str | int = Field(alias="SOURCE_CHAT")
    subscription_channel_id: str | int = Field(default="", alias="CHANNEL_ID")
    default_scan_limit: int = Field(default=500, alias="DEFAULT_SCAN_LIMIT")
    scan_concurrency: int = Field(default=4, ge=1, le=4, alias="SCAN_CONCURRENCY")
    supported_genres_raw: str = Field(
        default="afro_house,melodic_techno,tech_house,organic_house,progressive_house,deep_house",
        alias="SUPPORTED_GENRES",
    )
    genre_hashtag_prefix: str = Field(default="#", alias="GENRE_HASHTAG_PREFIX")
    admin_user_ids_raw: str = Field(default="", alias="ADMIN_USER_IDS")
    subscription_report_bot_token: str = Field(default="", alias="SUBSCRIPTION_REPORT_BOT_TOKEN")
    subscription_report_admin_ids_raw: str = Field(default="", alias="SUBSCRIPTION_REPORT_ADMIN_IDS")
    subscription_price_rub: int = Field(default=600, ge=0, alias="SUBSCRIPTION_PRICE_RUB")

    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8080, alias="API_PORT")
    admin_api_token: str = Field(default="", alias="ADMIN_API_TOKEN")
    enable_api: bool = Field(default=True, alias="ENABLE_API")
    miniapp_local: bool = Field(default=False, alias="MINIAPP_LOCAL")
    miniapp_delivery_enabled: bool = Field(default=True, alias="MINIAPP_DELIVERY_ENABLED")
    miniapp_auth_max_age: int = Field(default=3600, ge=60, le=86400, alias="MINIAPP_AUTH_MAX_AGE")
    subscription_sync_token: str = Field(default="", alias="SUBSCRIPTION_SYNC_TOKEN")
    spotify_api_base_url: str = Field(default="https://ausensbot.online", alias="SPOTIFY_API_BASE_URL")
    spotify_api_key: str = Field(default="", alias="SPOTIFY_API_KEY")
    spotify_partner_bot_id: int = Field(default=0, alias="SPOTIFY_PARTNER_BOT_ID")
    outbound_proxy_url: str = Field(default="", alias="OUTBOUND_PROXY_URL")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    temp_audio_dir: Path = Field(default=Path("/tmp/dj_ai_bot"), alias="TEMP_AUDIO_DIR")
    bot_max_audio_upload_bytes: int = Field(
        default=49 * 1024 * 1024,
        alias="BOT_MAX_AUDIO_UPLOAD_BYTES",
    )
    enable_zip_export: bool = Field(default=False, alias="ENABLE_ZIP_EXPORT")
    storage_enabled: bool = Field(default=False, alias="STORAGE_ENABLED")
    storage_endpoint_url: str = Field(default="", alias="STORAGE_ENDPOINT_URL")
    storage_access_key_id: str = Field(default="", alias="STORAGE_ACCESS_KEY_ID")
    storage_secret_access_key: str = Field(default="", alias="STORAGE_SECRET_ACCESS_KEY")
    storage_bucket: str = Field(default="", alias="STORAGE_BUCKET")
    storage_region: str = Field(default="", alias="STORAGE_REGION")
    storage_prefix: str = Field(default="tracks", alias="STORAGE_PREFIX")
    storage_use_ssl: bool = Field(default=True, alias="STORAGE_USE_SSL")

    @computed_field
    @property
    def supported_genres(self) -> list[str]:
        return [item.strip().lower() for item in self.supported_genres_raw.split(",") if item.strip()]

    @computed_field
    @property
    def admin_user_ids(self) -> set[int]:
        return {
            int(item.strip())
            for item in self.admin_user_ids_raw.split(",")
            if item.strip()
        }

    @computed_field
    @property
    def subscription_report_admin_ids(self) -> set[int]:
        report_ids = {
            int(item.strip())
            for item in self.subscription_report_admin_ids_raw.split(",")
            if item.strip()
        }
        return report_ids or self.admin_user_ids

    @computed_field
    @property
    def telethon_proxy(self) -> tuple[str, str, int, bool, str | None, str | None] | None:
        proxy_url = self.outbound_proxy_url.strip()
        if not proxy_url:
            return None

        parsed = urlparse(proxy_url)
        scheme = parsed.scheme.lower()
        if scheme not in {"socks5", "socks4", "http"}:
            raise ValueError(
                "OUTBOUND_PROXY_URL must use socks5, socks4, or http scheme"
            )
        if not parsed.hostname or not parsed.port:
            raise ValueError("OUTBOUND_PROXY_URL must include host and port")

        return (
            scheme,
            parsed.hostname,
            parsed.port,
            True,
            parsed.username,
            parsed.password,
        )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.temp_audio_dir.mkdir(parents=True, exist_ok=True)
    return settings
