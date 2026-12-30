"""Verify CareerPilot AI configuration & connectivity without printing secret values."""

from __future__ import annotations

import requests

from src.config import load_env


def main() -> None:
    env = load_env()
    checks = {
        "SUPABASE_URL": bool(env.supabase_url),
        "SUPABASE_PUBLISHABLE_KEY": bool(env.supabase_publishable_key),
        "SUPABASE_SERVICE_ROLE_KEY": bool(env.supabase_service_role_key),
        "DATABASE_URL": bool(env.database_url),
        "DIRECT_URL": bool(env.direct_url),
        "TELEGRAM_BOT_KEY": bool(env.telegram_bot_key),
        "TELEGRAM_CHAT_ID": bool(env.telegram_chat_id),
        "GOOGLE_CLIENT_ID": bool(env.google_client_id),
        "GOOGLE_CLIENT_SECRET": bool(env.google_client_secret),
        "REFRESH_TOKEN": bool(env.refresh_token),
        "GOOGLE_SHEETS_SPREADSHEET_ID": bool(env.google_sheets_spreadsheet_id),
    }
    print("=== Env Var Presence ===")
    for k, ok in checks.items():
        print(f"  [{'OK' if ok else 'MISSING'}] {k}")

    if env.has_telegram:
        try:
            r = requests.get(f"https://api.telegram.org/bot{env.telegram_bot_key}/getMe", timeout=10)
            data = r.json()
            bot = data.get("result", {}).get("username", "unknown") if data.get("ok") else data.get("description")
            print(f"[Telegram] ok={data.get('ok')} bot=@{bot}")
        except Exception as exc:
            print(f"[Telegram] error: {exc}")

    if env.has_supabase_storage:
        try:
            r = requests.get(
                f"{env.supabase_url.rstrip('/')}/storage/v1/bucket/careerpilot-resumes",
                headers={"apikey": env.supabase_service_role_key, "Authorization": f"Bearer {env.supabase_service_role_key}"},
                timeout=10,
            )
            print(f"[Supabase Storage] bucket HTTP {r.status_code}")
        except Exception as exc:
            print(f"[Supabase Storage] error: {exc}")

    if env.has_google:
        try:
            from src.sources.gmail_alerts import build_google_credentials
            creds = build_google_credentials(env)
            print(f"[Google OAuth] token refreshed={bool(creds.token)}")
        except Exception as exc:
            print(f"[Google OAuth] error: {exc}")


if __name__ == "__main__":
    main()
