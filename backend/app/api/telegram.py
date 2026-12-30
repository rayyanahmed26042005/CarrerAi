"""Telegram Webhook, interactive Q&A, Gmail reply scanning, and Daily Report routes."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.application import Application
from app.models.job import Job
from app.services.daily_report import build_daily_report, dispatch_daily_report
from app.services.gmail_service import gmail_service
from app.services.telegram_bot import telegram_bot

router = APIRouter(prefix="/api/v1", tags=["Telegram Bot & Automation"])


@router.post("/telegram/webhook")
async def telegram_webhook(request: Request, db: Session = Depends(get_db)):
    update = await request.json()
    return telegram_bot.handle_update(db, update)


@router.post("/telegram/set-webhook")
def configure_telegram_webhook(webhook_url: str):
    return telegram_bot.set_webhook(webhook_url)


@router.post("/telegram/send-job-alert/{job_id}")
def send_job_alert(job_id: str, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return telegram_bot.send_job_alert(db, job)


@router.post("/telegram/ask/{application_id}")
def ask_user_on_telegram(
    application_id: str,
    field_key: str = "salary_expectation",
    question: str = "What is your expected CTC / salary range for this role?",
    db: Session = Depends(get_db),
):
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found.")
    return telegram_bot.ask_application_question(db, app, field_key, question)


@router.get("/reports/daily/preview")
def preview_daily_report(db: Session = Depends(get_db)):
    return build_daily_report(db)


@router.post("/reports/daily/send")
def send_daily_report(send_email: bool = True, send_telegram: bool = True, db: Session = Depends(get_db)):
    return dispatch_daily_report(db, send_email=send_email, send_telegram=send_telegram)


@router.post("/outreach/scan-gmail-replies")
def scan_gmail_replies(query: str = "newer_than:7d", max_results: int = 15):
    res = gmail_service.list_recent_messages(query=query, max_results=max_results)
    if not res.get("ok"):
        return res
    interview_hits = []
    rejection_hits = []
    for m in res.get("messages", []):
        comb = f"{m.get('subject', '')} {m.get('snippet', '')}".lower()
        if any(k in comb for k in ["interview", "schedule a call", "technical round", "assessment"]):
            interview_hits.append(m)
        elif any(k in comb for k in ["unfortunately", "not moving forward", "regret to inform"]):
            rejection_hits.append(m)
    return {
        "ok": True,
        "scanned": len(res.get("messages", [])),
        "interview_signals": interview_hits,
        "rejection_signals": rejection_hits,
    }
