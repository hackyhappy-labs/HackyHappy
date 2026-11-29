from functools import lru_cache
import re

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./data/reservations.db"
    api_token: str = ""
    api_user_id: str = "legacy-user"
    user_token_hashes: dict[str, str] = Field(default_factory=dict)
    openwebui_user_subjects: dict[str, str] = Field(default_factory=dict)
    admin_token: str = ""
    admin_id: str = "admin"
    rail_provider: str = "mock"
    rail_timetable_url: str = ""
    rail_service_key: str = ""
    naver_client_id: str = ""
    naver_client_secret: str = ""
    hira_service_key: str = ""
    twilio_enabled: bool = False
    twilio_mock_mode: bool = True
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    twilio_webhook_public_base_url: str = ""
    twilio_max_call_duration_seconds: int = Field(default=600, ge=60, le=3600)
    twilio_approval_max_age_seconds: int = Field(default=86400, ge=60, le=604800)
    telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""
    telegram_user_subjects: dict[str, str] = Field(default_factory=dict)
    telegram_admin_chat_ids: list[str] = Field(default_factory=list)
    telegram_conversation_ttl_seconds: int = Field(default=86400, ge=300, le=604800)
    evidence_dir: str = "./data/evidence"
    evidence_max_bytes: int = 10 * 1024 * 1024

    @field_validator("telegram_user_subjects")
    @classmethod
    def validate_telegram_subject_map(cls, value: dict[str, str]) -> dict[str, str]:
        for telegram_user_id, subject in value.items():
            if (
                not telegram_user_id.isdecimal()
                or len(telegram_user_id) > 32
                or int(telegram_user_id) <= 0
                or str(int(telegram_user_id)) != telegram_user_id
                or not subject.strip()
                or subject != subject.strip()
                or len(subject.strip()) > 120
            ):
                raise ValueError("Telegram user mappings must use a numeric user ID and valid subject")
        if len(set(value.values())) != len(value):
            raise ValueError("A reservation subject may only be mapped once to Telegram")
        return value

    @field_validator("telegram_admin_chat_ids")
    @classmethod
    def validate_telegram_admin_chats(cls, value: list[str]) -> list[str]:
        normalized_ids = [chat_id.strip() for chat_id in value]
        for normalized in normalized_ids:
            if (
                len(normalized) > 32
                or not normalized.lstrip("-").isdecimal()
                or int(normalized) == 0
            ):
                raise ValueError("Telegram admin chat IDs must be numeric")
        if len(normalized_ids) != len(set(normalized_ids)):
            raise ValueError("Telegram admin chat IDs must be unique")
        return normalized_ids

    @model_validator(mode="after")
    def validate_telegram_configuration(self):
        if self.telegram_enabled:
            if not self.telegram_bot_token:
                raise ValueError("Telegram bot token is required when Telegram integration is enabled")
            if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", self.telegram_webhook_secret):
                raise ValueError("Telegram webhook secret must be 32-256 URL-safe characters")
            if not self.telegram_user_subjects:
                raise ValueError("At least one Telegram user-to-subject mapping is required")
            if not self.telegram_admin_chat_ids:
                raise ValueError("At least one Telegram administrator chat is required")
            valid_subjects = set(self.user_token_hashes)
            if self.api_token:
                valid_subjects.add(self.api_user_id)
            if any(
                subject not in valid_subjects or subject == self.admin_id
                for subject in self.telegram_user_subjects.values()
            ):
                raise ValueError(
                    "Telegram mappings must target authenticated non-administrator users"
                )
        return self

    model_config = SettingsConfigDict(
        env_prefix="RESERVATION_",
        env_file=".env",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
