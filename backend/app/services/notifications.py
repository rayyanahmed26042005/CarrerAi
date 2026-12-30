"""Notification service supporting Telegram Bot API and email (via Gmail service)."""
import logging
from typing import Any
import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


def send_telegram_message(text: str) -> dict[str, Any]:
    settings = get_settings()
    if not settings.telegram_bot_key or not settings.telegram_chat_id:
        return {
            "sent": False,
            "channel": "telegram",
            "reason": "TELEGRAM_BOT_KEY or TELEGRAM_CHAT_ID not configured.",
        }
    url = f"https://api.telegram.org/bot{settings.telegram_bot_key}/sendMessage"
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(url, json={"chat_id": settings.telegram_chat_id, "text": text})
            r.raise_for_status()
            return {"sent": True, "channel": "telegram", "response": r.json()}
    except Exception as exc:
        logger.warning("Telegram notification failed: %s", exc)
        return {"sent": False, "channel": "telegram", "error": str(exc)}
