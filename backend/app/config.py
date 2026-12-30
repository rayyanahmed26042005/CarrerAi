from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CareerPilot AI"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "dev-only-change-in-production"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'careerpilot.db').as_posix()}"

    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "careerpilot-resumes"
    direct_url: str = ""

    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_sslmode: str = "require"
    db_connect_retries: int = 3

    @property
    def is_psql_command(self) -> bool:
        return self.database_url.strip().lower().startswith("psql ")

    def _normalize_pg_url(self, raw: str) -> str:
        from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

        url = (raw or "").strip()
        if not url:
            return f"sqlite:///{(BASE_DIR / 'data' / 'careerpilot.db').as_posix()}"
        if url.lower().startswith("psql "):
            return url
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://") and "+psycopg" not in url and "+asyncpg" not in url:
            url = "postgresql+psycopg://" + url[len("postgresql://"):]

        # Strip Prisma/PgBouncer-only query params rejected by psycopg (e.g. ?pgbouncer=true)
        if url.startswith("postgresql+"):
            # Handle query string safely without breaking passwords containing special chars
            if "?" in url:
                base, qs = url.split("?", 1)
                kept = [
                    (k, v)
                    for k, v in parse_qsl(qs, keep_blank_values=True)
                    if k.lower() not in {"pgbouncer", "connection_limit", "pool_timeout", "schema"}
                ]
                has_ssl = any(k.lower() == "sslmode" for k, _ in kept)
                if not has_ssl and "localhost" not in base and "127.0.0.1" not in base:
                    kept.append(("sslmode", self.db_sslmode))
                url = f"{base}?{urlencode(kept)}" if kept else base
            elif "localhost" not in url and "127.0.0.1" not in url:
                url = f"{url}?sslmode={self.db_sslmode}"
        return url

    @property
    def normalized_database_url(self) -> str:
        return self._normalize_pg_url(self.database_url)

    @property
    def normalized_direct_url(self) -> str:
        return self._normalize_pg_url(self.direct_url or self.database_url)

    # Configurable LLM provider
    llm_provider: str = "local_rules"  # local_rules | gemini | openai_compatible
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    # Google Integrations (single unified refresh token for Gmail + Sheets)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/integrations/google/callback"
    google_refresh_token: str = ""
    refresh_token: str = ""  # alias if REFRESH_TOKEN is set in .env
    google_gmail_refresh_token: str = ""
    google_sheets_refresh_token: str = ""
    google_sheets_spreadsheet_id: str = ""
    use_plugin_cli_bridge: bool = True

    @property
    def effective_google_refresh_token(self) -> str:
        return self.google_refresh_token or self.refresh_token

    @property
    def effective_gmail_refresh_token(self) -> str:
        return self.effective_google_refresh_token or self.google_gmail_refresh_token

    @property
    def effective_sheets_refresh_token(self) -> str:
        return self.effective_google_refresh_token or self.google_sheets_refresh_token

    # Notifications
    telegram_bot_key: str = ""
    telegram_chat_id: str = ""
    notification_email: str = ""

    # Storage
    storage_dir: str = str(BASE_DIR / "data" / "storage")

    # Safety & Quotas
    default_autonomous_send: bool = False
    daily_email_quota: int = 15
    daily_application_prep_quota: int = 30
    daily_application_submit_quota: int = 10
    daily_resume_generation_quota: int = 25
    daily_discovery_run_quota: int = 10

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.storage_dir)
        p.mkdir(parents=True, exist_ok=True)
        (p / "originals").mkdir(parents=True, exist_ok=True)
        (p / "generated").mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
