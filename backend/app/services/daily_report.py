"""Daily report generator delivering real Supabase PostgreSQL metrics via Gmail and Telegram."""
from datetime import datetime, timedelta, timezone
from typing import Any
from sqlalchemy.orm import Session

from app.models.application import Application, Interview, Offer
from app.models.enums import (
    ApplicationStatus,
    ApprovalStatus,
    EligibilityStatus,
    EmailStatus,
    FollowUpStatus,
    MatchClassification,
)
from app.models.job import Job, JobMatch
from app.models.ops import Approval
from app.models.outreach import EmailMessage, EmailThread, FollowUp
from app.models.profile import User
from app.services.gmail_service import gmail_service
from app.services.telegram_bot import telegram_bot


def build_daily_report(db: Session) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    metrics = {
        "date": now.strftime("%d %B %Y"),
        "jobs_discovered_today": db.query(Job).filter(Job.created_at >= today_start).count(),
        "jobs_discovered_total": db.query(Job).count(),
        "eligible_jobs": db.query(JobMatch).filter(JobMatch.eligibility_status == EligibilityStatus.ELIGIBLE).count(),
        "excellent_matches": db.query(JobMatch).filter(JobMatch.classification == MatchClassification.EXCELLENT).count(),
        "applications_prepared": db.query(Application).filter(Application.status.in_([ApplicationStatus.PREPARED, ApplicationStatus.APPROVAL_PENDING])).count(),
        "applications_submitted": db.query(Application).filter(Application.status == ApplicationStatus.SUBMITTED).count(),
        "pending_approvals": db.query(Approval).filter(Approval.status == ApprovalStatus.PENDING).count(),
        "emails_drafted": db.query(EmailMessage).filter(EmailMessage.status.in_([EmailStatus.DRAFT, EmailStatus.APPROVAL_PENDING])).count(),
        "recruiter_replies": db.query(EmailThread).filter(EmailThread.has_reply.is_(True)).count(),
        "interviews": db.query(Interview).count(),
        "offers": db.query(Offer).count(),
        "follow_ups_due": db.query(FollowUp).filter(FollowUp.status.in_([FollowUpStatus.SCHEDULED, FollowUpStatus.DRAFT_READY]), FollowUp.due_at <= now + timedelta(days=1)).count(),
    }

    subject = f"CareerPilot AI — Daily Report ({metrics['date']})"
    text = (
        f"CareerPilot AI Daily Report — {metrics['date']}\n"
        f"----------------------------------------------\n"
        f"Jobs discovered today : {metrics['jobs_discovered_today']} ({metrics['jobs_discovered_total']} total)\n"
        f"Eligible jobs         : {metrics['eligible_jobs']}\n"
        f"Excellent matches     : {metrics['excellent_matches']}\n"
        f"Applications prepared : {metrics['applications_prepared']}\n"
        f"Applications submitted: {metrics['applications_submitted']}\n"
        f"Pending approvals     : {metrics['pending_approvals']}\n"
        f"Recruiter replies     : {metrics['recruiter_replies']}\n"
        f"Interviews            : {metrics['interviews']}\n"
        f"Offers                : {metrics['offers']}\n"
        f"Follow-ups due        : {metrics['follow_ups_due']}\n"
    )
    return {"subject": subject, "body": text, "metrics": metrics}


def dispatch_daily_report(db: Session, send_email: bool = True, send_telegram: bool = True) -> dict[str, Any]:
    rep = build_daily_report(db)
    user = db.query(User).first()
    results: dict[str, Any] = {"metrics": rep["metrics"]}
    if send_email and user and user.email:
        results["gmail"] = gmail_service.send_email(user.email, rep["subject"], rep["body"])
    if send_telegram:
        results["telegram"] = telegram_bot.send_message(f"📊 <b>{rep['subject']}</b>\n\n<pre>{rep['body']}</pre>")
    return results
