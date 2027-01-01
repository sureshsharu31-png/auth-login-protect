"""Application settings loaded from environment variables or a local .env file."""

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, AnyHttpUrl, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_NAME = "Auth Login & Protect API"
APP_VERSION = "1.0.0"


class Settings(BaseSettings):
    """Runtime configuration.

    Only the Supabase anon / publishable key is used. A service-role key is
    never required or read by this application.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        frozen=True,
    )

    app_name: str = APP_NAME
    app_version: str = APP_VERSION
    supabase_url: AnyHttpUrl = Field(
        validation_alias=AliasChoices("SUPABASE_URL", "supabase_url"),
        description="Supabase project URL.",
    )
    supabase_key: SecretStr = Field(
        validation_alias=AliasChoices(
            "SUPABASE_KEY",
            "SUPABASE_ANON_KEY",
            "SUPABASE_PUBLISHABLE_KEY",
            "supabase_key",
        ),
        description="Supabase anon / publishable key. Never use a service-role key.",
    )
    logout_scope: Literal["global", "local", "others"] = Field(
        default="global",
        validation_alias=AliasChoices("LOGOUT_SCOPE", "logout_scope"),
        description="Scope passed to Supabase Auth when logging out.",
    )
    # LLM settings for support-message triage. All are optional in Stage 0 so
    # the existing authentication routes keep working without LLM values.
    llm_base_url: str = Field(
        default="",
        validation_alias=AliasChoices("LLM_BASE_URL", "llm_base_url"),
        description="Base URL of the OpenAI-compatible LLM API.",
    )
    llm_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("LLM_API_KEY", "llm_api_key"),
        description="API key for the LLM provider. Never commit a real key.",
    )
    llm_model: str = Field(
        default="",
        validation_alias=AliasChoices("LLM_MODEL", "llm_model"),
        description="Model name used for triage classification.",
    )
    llm_stub: bool = Field(
        default=True,
        validation_alias=AliasChoices("LLM_STUB", "llm_stub"),
        description="When true, use a local stub with no network calls.",
    )
    llm_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("LLM_ENABLED", "llm_enabled"),
        description="When true, allow calls to the LLM provider.",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings. Raises a validation error if required values are missing."""

    return Settings()
