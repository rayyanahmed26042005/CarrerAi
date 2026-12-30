import os
import tempfile
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

_TMP_DIR = tempfile.mkdtemp(prefix="careerpilot_tg_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR, 'tg_test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(Path(_TMP_DIR, "storage"))
os.environ["LLM_PROVIDER"] = "local_rules"
os.environ["TELEGRAM_CHAT_ID"] = "123456789"

from app.main import app  # noqa: E402
from app.services.telegram_bot import telegram_bot  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_telegram_interactive_apply_and_salary_qa(client):
    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Remote AI Engineer",
            "company": "RemoteAI Corp",
            "location": "Remote India",
            "description": "Python, FastAPI, LLM, RAG fresher role.",
            "application_url": "https://example.com/remote-ai",
            "external_job_id": "rem-1",
        },
    ).json()

    with patch.object(telegram_bot, "send_message", return_value={"ok": True}), \
         patch.object(telegram_bot, "answer_callback", return_value={"ok": True}), \
         patch("app.services.telegram_bot.sheets_service.sync_to_sheets", return_value={"synced": True}), \
         patch.object(type(telegram_bot), "owner_chat_id", new_callable=lambda: property(lambda _self: "123456789")):
        # 1. Unauthorized chat must be rejected
        bad = client.post(
            "/api/v1/telegram/webhook",
            json={"message": {"chat": {"id": 999999}, "text": "/status"}},
        )
        assert bad.json()["ok"] is False

        # 2. Authorized user clicks "Yes, Prepare Apply"
        cb = client.post(
            "/api/v1/telegram/webhook",
            json={
                "callback_query": {
                    "id": "cb-1",
                    "message": {"chat": {"id": 123456789}},
                    "data": f"apply:{job['id']}",
                }
            },
        )
        assert cb.json()["ok"] is True
        app_id = cb.json()["application_id"]

        # 3. User replies naturally with salary expectation
        rep = client.post(
            "/api/v1/telegram/webhook",
            json={"message": {"chat": {"id": 123456789}, "text": "12-15 LPA"}},
        )
        assert rep.json()["ok"] is True
        assert rep.json()["field_key"] == "salary_expectation"

        # 4. Verify salary expectation persisted in application.prepared_answers
        apps = client.get("/api/v1/applications").json()
        target = next(a for a in apps if a["id"] == app_id)
        assert target["prepared_answers"]["salary_expectation"] == "12-15 LPA"

        # 5. Pause & resume via Telegram commands
        assert client.post("/api/v1/telegram/webhook", json={"message": {"chat": {"id": 123456789}, "text": "/pause"}}).json()["command"] == "pause"
        assert client.post("/api/v1/telegram/webhook", json={"message": {"chat": {"id": 123456789}, "text": "/resume"}}).json()["command"] == "resume"


def test_daily_report_preview_and_thank_you_template(client):
    rep = client.get("/api/v1/reports/daily/preview")
    assert rep.status_code == 200
    assert "CareerPilot AI" in rep.json()["subject"]
    assert "metrics" in rep.json()

    d = client.post(
        "/api/v1/emails/draft",
        json={"to_email": "interviewer@example.com", "purpose": "interview_thank_you"},
    )
    assert d.status_code == 201
    assert "thank you" in d.json()["subject"].lower()
