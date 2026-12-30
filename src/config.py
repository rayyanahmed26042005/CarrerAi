"""Configuration & environment loader for CareerPilot AI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT_DIR / "config" / "profile.yaml"


@dataclass
class EnvSettings:
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_service_role_key: str = ""
    database_url: str = ""
    direct_url: str = ""
    telegram_bot_key: str = ""
    telegram_chat_id: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    refresh_token: str = ""
    google_sheets_spreadsheet_id: str = ""

    @property
    def has_supabase_storage(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)

    @property
    def has_database(self) -> bool:
        return bool(self.database_url or self.direct_url)

    @property
    def has_google(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret and self.refresh_token)

    @property
    def has_sheets(self) -> bool:
        return bool(self.has_google and self.google_sheets_spreadsheet_id)

    @property
    def has_telegram(self) -> bool:
        return bool(self.telegram_bot_key and self.telegram_chat_id)


def _clean_env(name: str) -> str:
    return os.getenv(name, "").strip().strip('"').strip("'")


def load_env() -> EnvSettings:
    return EnvSettings(
        supabase_url=_clean_env("SUPABASE_URL").rstrip("/"),
        supabase_publishable_key=_clean_env("SUPABASE_PUBLISHABLE_KEY"),
        supabase_service_role_key=_clean_env("SUPABASE_SERVICE_ROLE_KEY"),
        database_url=_clean_env("DATABASE_URL"),
        direct_url=_clean_env("DIRECT_URL"),
        telegram_bot_key=_clean_env("TELEGRAM_BOT_KEY"),
        telegram_chat_id=_clean_env("TELEGRAM_CHAT_ID"),
        google_client_id=_clean_env("GOOGLE_CLIENT_ID"),
        google_client_secret=_clean_env("GOOGLE_CLIENT_SECRET"),
        refresh_token=_clean_env("REFRESH_TOKEN"),
        google_sheets_spreadsheet_id=_clean_env("GOOGLE_SHEETS_SPREADSHEET_ID"),
    )


def load_profile_config(path: Path | str = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)
