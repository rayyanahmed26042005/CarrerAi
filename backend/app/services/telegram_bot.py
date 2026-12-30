"""Smart Two-Way Telegram Bot service for CareerPilot AI.

Capabilities:
- Sends rich job match notifications with one-click Inline Keyboard buttons (Apply / ATS Optimize / Skip).
- Interactive Q&A state persisted in PostgreSQL (`approvals` table with `status=PENDING` & payload `awaiting_reply=True`):
  asks missing application details (salary expectation, notice period, relocation, custom questions) directly in Telegram
  and saves the user's reply straight into `applications.prepared_answers`.
- Handles slash commands (/start, /status, /jobs, /discover, /report, /pause, /resume) and free-text chat
  via configurable LLM when configured.
- Strict owner authorization: only accepts commands from configured `TELEGRAM_CHAT_ID`.
"""
import logging
from datetime import datetime, timezone
from typing import Any
import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.application import Application
from app.models.enums import ApplicationStatus, ApprovalStatus, ApprovalType, EligibilityStatus
from app.models.job import Job, JobMatch
from app.models.ops import Approval
from app.models.profile import User
from app.services.application import prepare_application
from app.services.ats_engine import optimize_resume_for_job
from app.services.job_discovery import discover_all_enabled_sources
from app.services.llm import llm_service
from app.services.matching import match_all_active_jobs
from app.services.sheets_service import sheets_service

logger = logging.getLogger(__name__)


class TelegramBotService:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def token(self) -> str:
        return self.settings.telegram_bot_key

    @property
    def owner_chat_id(self) -> str:
        return str(self.settings.telegram_chat_id or "").strip()

    @property
    def api_base(self) -> str:
        return f"https://api.telegram.org/bot{self.token}"

    def _post(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.token:
            return {"ok": False, "error": "TELEGRAM_BOT_KEY not configured."}
        try:
            with httpx.Client(timeout=15.0) as client:
                r = client.post(f"{self.api_base}/{method}", json=payload)
                return r.json()
        except Exception as exc:
            logger.warning("Telegram API %s failed: %s", method, exc)
            return {"ok": False, "error": str(exc)}

    def send_message(
        self,
        text: str,
        chat_id: str | int | None = None,
        reply_markup: dict[str, Any] | None = None,
        parse_mode: str = "HTML",
    ) -> dict[str, Any]:
        target = str(chat_id or self.owner_chat_id).strip()
        if not target:
            return {"ok": False, "error": "TELEGRAM_CHAT_ID not configured."}
        body: dict[str, Any] = {"chat_id": target, "text": text, "parse_mode": parse_mode}
        if reply_markup:
            body["reply_markup"] = reply_markup
        return self._post("sendMessage", body)

    def answer_callback(self, callback_query_id: str, text: str = "Received") -> dict[str, Any]:
        return self._post("answerCallbackQuery", {"callback_query_id": callback_query_id, "text": text})

    def set_webhook(self, webhook_url: str) -> dict[str, Any]:
        return self._post("setWebhook", {"url": webhook_url, "allowed_updates": ["message", "callback_query"]})

    def send_job_alert(self, db: Session, job: Job, chat_id: str | None = None) -> dict[str, Any]:
        """Sends a matched job card with one-click Apply / ATS Optimize / Skip buttons."""
        m: JobMatch | None = job.match_summary
        score_str = f"{m.overall_score}/100 ({m.classification.value})" if m else "Unscored"
        elig_str = m.eligibility_status.value if m else "UNKNOWN"
        profile_str = m.best_profile.name if (m and m.best_profile) else "General"
        missing_str = ", ".join((m.missing_skills or [])[:5]) if m else "None"

        text = (
            f"🎯 <b>New Job Match Found</b>\n\n"
            f"<b>Role:</b> {job.title}\n"
            f"<b>Company:</b> {job.company}\n"
            f"<b>Location:</b> {job.location or 'Unspecified'}\n"
            f"<b>Score:</b> {score_str}\n"
            f"<b>Eligibility:</b> {elig_str}\n"
            f"<b>Best Profile:</b> {profile_str}\n"
            f"<b>Missing Skills:</b> {missing_str or 'None'}\n\n"
            f"Should I prepare your tailored application?"
        )
        keyboard = {
            "inline_keyboard": [
                [
                    {"text": "✅ Yes, Prepare Apply", "callback_data": f"apply:{job.id}"},
                    {"text": "✨ ATS Optimize", "callback_data": f"ats:{job.id}"},
                ],
                [
                    {"text": "❌ Skip", "callback_data": f"skip:{job.id}"},
                    {"text": "🔗 Open Link", "url": job.application_url},
                ],
            ]
        }
        return self.send_message(text, chat_id=chat_id, reply_markup=keyboard)

    def ask_application_question(
        self,
        db: Session,
        application: Application,
        field_key: str,
        question_text: str,
        chat_id: str | None = None,
    ) -> dict[str, Any]:
        """Sends a dynamic question (e.g. salary expectation) on Telegram and records pending state in PostgreSQL."""
        ap = Approval(
            approval_type=ApprovalType.APPLICATION_SUBMIT,
            entity_type="application",
            entity_id=application.id,
            title=f"Question for {application.job.company if application.job else 'Application'}: {field_key}",
            description=question_text,
            payload={
                "awaiting_reply": True,
                "field_key": field_key,
                "application_id": application.id,
                "question": question_text,
            },
            status=ApprovalStatus.PENDING,
        )
        db.add(ap)
        db.commit()
        db.refresh(ap)

        comp = application.job.company if application.job else "Company"
        role = application.job.title if application.job else "Role"
        msg = (
            f"❓ <b>Input Needed for Application</b>\n"
            f"<b>{comp}</b> — {role}\n\n"
            f"{question_text}\n\n"
            f"<i>Just reply directly to this chat with your answer and I will save it to your application.</i>"
        )
        res = self.send_message(msg, chat_id=chat_id)
        return {"approval_id": ap.id, "telegram": res}

    def handle_update(self, db: Session, update: dict[str, Any]) -> dict[str, Any]:
        """Processes incoming Telegram webhook update (inline button callback OR chat reply)."""
        user = db.query(User).first()
        if not user:
            return {"ok": False, "error": "Master user not initialized."}

        # 1. Inline keyboard button click
        if "callback_query" in update:
            cb = update["callback_query"]
            cb_id = cb["id"]
            chat_id = str(cb["message"]["chat"]["id"])
            data = cb.get("data", "")

            if self.owner_chat_id and chat_id != self.owner_chat_id:
                self.answer_callback(cb_id, "Unauthorized chat.")
                return {"ok": False, "error": "Unauthorized"}

            if ":" in data:
                action, job_id = data.split(":", 1)
                job = db.query(Job).filter(Job.id == job_id).first()
                if not job:
                    self.answer_callback(cb_id, "Job not found.")
                    return {"ok": False, "error": "Job not found"}

                if action == "apply":
                    app, created = prepare_application(db, user, job)
                    sync_res = sheets_service.sync_to_sheets(db)
                    self.answer_callback(cb_id, "Prepared!" if created else "Already prepared")
                    sheet_note = "✅ Synced to Google Sheets." if sync_res.get("synced") else f"⚠️ Sheets sync issue: {sync_res.get('error') or sync_res.get('reason')}"
                    self.send_message(
                        f"✅ <b>Application {'Prepared' if created else 'Already Prepared'}</b>\n"
                        f"{job.company} — {job.title}\n"
                        f"Status: <code>{app.status.value}</code>\n"
                        f"{sheet_note}\n"
                        f"Next: Submit at permitted portal link (CAPTCHA/MFA/legal declarations stay human-reviewed).",
                        chat_id=chat_id,
                    )
                    # Ask salary expectation if missing
                    if "salary_expectation" not in (app.prepared_answers or {}):
                        self.ask_application_question(
                            db,
                            app,
                            "salary_expectation",
                            f"What is your expected CTC / salary range for {job.title} at {job.company}?",
                            chat_id=chat_id,
                        )
                    return {"ok": True, "action": "apply", "application_id": app.id, "sheets_synced": sync_res.get("synced", False)}

                if action == "ats":
                    self.answer_callback(cb_id, "Running ATS optimizer…")
                    rep = optimize_resume_for_job(db, user, job, fetch_web=False)
                    sync_res = sheets_service.sync_to_sheets(db)
                    sheet_note = "✅ Synced to Google Sheets." if sync_res.get("synced") else f"⚠️ Sheets sync issue: {sync_res.get('error') or sync_res.get('reason')}"
                    self.send_message(
                        f"✨ <b>ATS Resume Optimized</b> — {job.company}\n"
                        f"Internal Estimate: <b>{rep['compatibility_report']['original_estimate']['total_score']} → "
                        f"{rep['compatibility_report']['modified_estimate']['total_score']}/100</b>\n"
                        f"Missing (not fabricated): {', '.join(rep['missing_skills_report']['mandatory_missing']) or 'None'}\n"
                        f"Saved as new unapproved version <code>{rep['tailored_resume_version_id'][:8]}</code>.\n"
                        f"{sheet_note}",
                        chat_id=chat_id,
                    )
                    return {"ok": True, "action": "ats", "version_id": rep["tailored_resume_version_id"], "sheets_synced": sync_res.get("synced", False)}

                if action == "skip":
                    self.answer_callback(cb_id, "Skipped")
                    self.send_message(f"⏭ Skipped <b>{job.company}</b> — {job.title}.", chat_id=chat_id)
                    return {"ok": True, "action": "skip"}

            self.answer_callback(cb_id, "Unknown action")
            return {"ok": False, "error": "Unknown callback action"}

        # 2. Text message / natural-language reply
        message = update.get("message") or {}
        chat_id = str((message.get("chat") or {}).get("id", ""))
        text = (message.get("text") or "").strip()
        if not text:
            return {"ok": True, "ignored": True}

        if self.owner_chat_id and chat_id != self.owner_chat_id:
            return {"ok": False, "error": "Unauthorized chat"}

        if text.startswith("/start"):
            self.send_message(
                f"👋 <b>CareerPilot AI Bot Connected</b>\n"
                f"Your Chat ID: <code>{chat_id}</code>\n\n"
                f"Commands:\n"
                f"/status — Live pipeline summary\n"
                f"/discover — Run job discovery & matching now\n"
                f"/jobs — Show top eligible matches with Apply buttons\n"
                f"/sync — Check & sync all tables to Google Sheets\n"
                f"/pause — Pause all automation\n"
                f"/resume — Resume automation\n\n"
                f"Whenever I need your salary expectation or an application answer, I'll ask you right here!",
                chat_id=chat_id,
            )
            return {"ok": True, "command": "start", "chat_id": chat_id}

        if text.startswith("/pause"):
            user.automation_paused = True
            db.commit()
            self.send_message("⏸ Global automation <b>PAUSED</b>.", chat_id=chat_id)
            return {"ok": True, "command": "pause"}

        if text.startswith("/resume"):
            user.automation_paused = False
            db.commit()
            self.send_message("▶️ Global automation <b>RESUMED</b>.", chat_id=chat_id)
            return {"ok": True, "command": "resume"}

        if text.startswith("/status"):
            jobs_n = db.query(Job).count()
            apps_n = db.query(Application).count()
            pending_n = db.query(Approval).filter(Approval.status == ApprovalStatus.PENDING).count()
            self.send_message(
                f"📊 <b>CareerPilot Live Status</b>\n"
                f"Jobs discovered: <b>{jobs_n}</b>\n"
                f"Applications: <b>{apps_n}</b>\n"
                f"Pending approvals/questions: <b>{pending_n}</b>\n"
                f"Automation: <b>{'PAUSED' if user.automation_paused else 'ACTIVE'}</b>",
                chat_id=chat_id,
            )
            return {"ok": True, "command": "status"}

        if text.startswith("/sync"):
            self.send_message("🔄 Checking & syncing all tables to Google Sheets…", chat_id=chat_id)
            sync_res = sheets_service.sync_to_sheets(db)
            if sync_res.get("synced"):
                rc = sync_res.get("row_counts", {})
                self.send_message(
                    f"✅ <b>Google Sheets Sync OK</b>\n"
                    f"Jobs: {rc.get('DiscoveredJobs', 0)} · Apps: {rc.get('Applications', 0)} · "
                    f"Profiles: {rc.get('CareerProfiles', 0)} · Resumes: {rc.get('ResumeVersions', 0)} · "
                    f"Recruiters: {rc.get('Recruiters', 0)}",
                    chat_id=chat_id,
                )
            else:
                self.send_message(
                    f"⚠️ <b>Google Sheets Sync Failed</b>\n{sync_res.get('error') or sync_res.get('reason')}",
                    chat_id=chat_id,
                )
            return {"ok": bool(sync_res.get("synced")), "command": "sync", "result": sync_res}

        if text.startswith("/discover"):
            self.send_message("🔎 Searching permitted job sources now…", chat_id=chat_id)
            disc = discover_all_enabled_sources(db, limit_per_source=15)
            mat = match_all_active_jobs(db, user)
            sync_res = sheets_service.sync_to_sheets(db)
            sheet_note = "✅ Google Sheets synced." if sync_res.get("synced") else f"⚠️ Sheets sync issue: {sync_res.get('error') or sync_res.get('reason')}"
            self.send_message(
                f"✅ Discovery complete!\n"
                f"Fetched: <b>{disc['total_fetched']}</b> ({disc['total_inserted']} new)\n"
                f"Eligible: <b>{mat['eligible']}</b> | Excellent: <b>{mat['excellent']}</b>\n"
                f"{sheet_note}",
                chat_id=chat_id,
            )
            return {"ok": True, "command": "discover", "sheets_synced": sync_res.get("synced", False)}

        if text.startswith("/jobs"):
            top = (
                db.query(JobMatch)
                .filter(JobMatch.eligibility_status == EligibilityStatus.ELIGIBLE)
                .order_by(JobMatch.overall_score.desc())
                .limit(3)
                .all()
            )
            if not top:
                self.send_message("No eligible jobs matched yet. Send /discover to fetch live openings.", chat_id=chat_id)
                return {"ok": True, "sent": 0}
            for m in top:
                self.send_job_alert(db, m.job, chat_id=chat_id)
            return {"ok": True, "sent": len(top)}

        # Check if user is replying to a pending interactive question (e.g., salary expectation)
        pending_q = (
            db.query(Approval)
            .filter(Approval.status == ApprovalStatus.PENDING)
            .order_by(Approval.created_at.desc())
            .all()
        )
        for ap in pending_q:
            if (ap.payload or {}).get("awaiting_reply"):
                app_id = ap.payload.get("application_id")
                field_key = ap.payload.get("field_key", "custom_answer")
                app = db.query(Application).filter(Application.id == app_id).first()
                if app:
                    answers = dict(app.prepared_answers or {})
                    answers[field_key] = text
                    app.prepared_answers = answers
                    app.last_status_change_at = datetime.now(timezone.utc)
                ap.status = ApprovalStatus.APPROVED
                ap.decision_notes = text
                ap.decided_at = datetime.now(timezone.utc)
                db.commit()
                sync_res = sheets_service.sync_to_sheets(db)
                sheet_note = "✅ Synced to Google Sheets." if sync_res.get("synced") else f"⚠️ Sheets sync issue: {sync_res.get('error') or sync_res.get('reason')}"
                self.send_message(
                    f"💾 Saved <b>{field_key.replace('_', ' ')}</b>: <i>{text}</i>\n"
                    f"Application updated in Supabase PostgreSQL.\n{sheet_note}",
                    chat_id=chat_id,
                )
                return {"ok": True, "answered_approval_id": ap.id, "field_key": field_key, "sheets_synced": sync_res.get("synced", False)}

        # Smart fallback chat via configured LLM (or concise helpful reply)
        jobs_n = db.query(Job).count()
        apps_n = db.query(Application).count()
        reply = llm_service.generate_text(
            prompt=f"User message to CareerPilot AI Telegram bot: '{text}'. Live stats: {jobs_n} jobs, {apps_n} applications. Reply concisely in 1-2 sentences.",
            system_instruction="Never fabricate jobs or actions not executed.",
            fallback="Got your message! Use /jobs to review top matches, /discover to search now, or /status for live counts.",
        )
        self.send_message(reply, chat_id=chat_id)
        return {"ok": True, "replied": True}


telegram_bot = TelegramBotService()
