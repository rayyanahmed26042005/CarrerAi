"""Local Telegram long-polling runner for testing @ByteGobot before Cloud Run webhook deployment.
Run: python -m app.telegram_poller
"""
import logging
import time
import httpx

from app.database import SessionLocal, init_db
from app.services.seed import seed_database
from app.services.telegram_bot import telegram_bot

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("careerpilot.telegram")


def run_poller() -> None:
    if not telegram_bot.token:
        raise RuntimeError("TELEGRAM_BOT_KEY is not set in .env")
    init_db()
    db = SessionLocal()
    seed_database(db)
    db.close()

    logger.info("Polling @ByteGobot updates… Send /start to your bot in Telegram.")
    offset = 0
    while True:
        try:
            with httpx.Client(timeout=35.0) as client:
                r = client.get(
                    f"{telegram_bot.api_base}/getUpdates",
                    params={"offset": offset, "timeout": 25},
                )
                data = r.json()
            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                db = SessionLocal()
                try:
                    res = telegram_bot.handle_update(db, upd)
                    logger.info("Handled update %s -> %s", upd["update_id"], res)
                finally:
                    db.close()
        except Exception as exc:
            logger.warning("Poller error: %s", exc)
            time.sleep(3)


if __name__ == "__main__":
    run_poller()
