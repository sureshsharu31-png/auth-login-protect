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


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings. Raises a validation error if required values are missing."""

    return Settings()
