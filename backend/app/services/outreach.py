"""Recruiter outreach, draft generation, suppression enforcement, and follow-up management."""
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.models.enums import ApprovalStatus, ApprovalType, EmailDirection, EmailStatus, FollowUpStatus
from app.models.job import Job
from app.models.ops import Approval
from app.models.outreach import EmailMessage, EmailThread, FollowUp, Recruiter
from app.models.profile import CareerProfile, User
from app.models.resume import ResumeVersion
from app.services.llm import llm_service


def is_email_suppressed(db: Session, email: str) -> tuple[bool, str | None]:
    rec = (
        db.query(Recruiter)
        .filter(Recruiter.email == email.lower().strip(), Recruiter.do_not_contact.is_(True))
        .first()
    )
    if rec:
        return True, rec.suppression_reason or "Marked as Do Not Contact"
    return False, None


def draft_outreach_email(
    db: Session,
    user: User,
    to_email: str,
    purpose: str = "recruiter_outreach",
    recruiter: Recruiter | None = None,
    job: Job | None = None,
    career_profile: CareerProfile | None = None,
    resume_version: ResumeVersion | None = None,
    custom_note: str | None = None,
) -> EmailMessage:
    clean_to = to_email.strip().lower()
    suppressed, reason = is_email_suppressed(db, clean_to)
    greeting_name = recruiter.full_name.split()[0] if recruiter and recruiter.full_name else "Hiring Team"
    company_name = (job.company if job else None) or (recruiter.company if recruiter else "your team")
    role_title = job.title if job else (career_profile.target_roles[0] if career_profile and career_profile.target_roles else "Entry-Level Software / AI Engineer")

    if purpose == "referral":
        subject = f"Referral Inquiry: {role_title} at {company_name} — {user.full_name}"
        fallback_body = (
            f"Hi {greeting_name},\n\n"
            f"I hope you are doing well. I am a final-year {user.degree} student at {user.college} (graduating {user.graduation_year}) "
            f"and recently came across the {role_title} opening at {company_name}.\n\n"
            f"{custom_note or 'I would truly appreciate it if you could share any advice or consider referring me for the role.'}\n\n"
            f"Thank you for your time!\nBest regards,\n{user.full_name}"
        )
    elif purpose == "follow_up":
        subject = f"Following up: {role_title} — {user.full_name}"
        fallback_body = (
            f"Hi {greeting_name},\n\n"
            f"I wanted to briefly follow up on my previous note regarding the {role_title} opportunity at {company_name}. "
            f"I remain very interested and would be glad to share any additional details.\n\n"
            f"Best regards,\n{user.full_name}"
        )
    elif purpose == "interview_thank_you":
        subject = f"Thank You — {role_title} Interview at {company_name}"
        fallback_body = (
            f"Hi {greeting_name},\n\n"
            f"Thank you for taking the time to speak with me today about the {role_title} position at {company_name}. "
            f"I really enjoyed learning more about the team and the work ahead.\n\n"
            f"{custom_note or 'Please let me know if there is any additional information I can provide. I look forward to hearing about the next steps.'}\n\n"
            f"Best regards,\n{user.full_name}"
        )
    else:
        subject = f"Entry-Level Application Interest: {role_title} — {user.full_name}"
        fallback_body = (
            f"Hi {greeting_name},\n\n"
            f"I am {user.full_name}, a final-year {user.degree} undergraduate at {user.college} (Class of {user.graduation_year}), "
            f"based in {user.primary_location}. I am reaching out regarding the {role_title} role at {company_name}.\n\n"
            f"{custom_note or 'My technical interests span Edge AI, Android, Embedded C++, Generative/Agentic AI, and Backend Engineering, and I would love to share my resume.'}\n\n"
            f"Best regards,\n{user.full_name}"
        )

    body = fallback_body
    if not custom_note:
        body = llm_service.generate_text(
            prompt=(
                f"Write a concise, polite, truthful {purpose} email from {user.full_name} "
                f"({user.degree}, {user.college}, {user.graduation_year}) to {greeting_name} at {company_name} "
                f"regarding {role_title}. Do NOT invent skills, projects, or metrics."
            ),
            system_instruction="Keep it under 120 words. Never fabricate qualifications.",
            fallback=fallback_body,
        )

    thread = EmailThread(
        job_id=job.id if job else None,
        recruiter_id=recruiter.id if recruiter else None,
        subject=subject,
        has_reply=False,
        last_message_at=datetime.now(timezone.utc),
        status="SUPPRESSED" if suppressed else "DRAFT",
    )
    db.add(thread)
    db.flush()

    status = EmailStatus.SUPPRESSED if suppressed else EmailStatus.APPROVAL_PENDING
    msg = EmailMessage(
        thread_id=thread.id,
        recruiter_id=recruiter.id if recruiter else None,
        job_id=job.id if job else None,
        career_profile_id=career_profile.id if career_profile else None,
        resume_version_id=resume_version.id if resume_version else None,
        direction=EmailDirection.OUTBOUND,
        to_email=clean_to,
        from_email=user.email,
        subject=subject,
        body=body,
        status=status,
        error_message=f"Suppressed: {reason}" if suppressed else None,
    )
    db.add(msg)
    db.flush()

    if not suppressed:
        db.add(
            Approval(
                approval_type=ApprovalType.FOLLOW_UP_SEND if purpose == "follow_up" else ApprovalType.EMAIL_SEND,
                entity_type="email_message",
                entity_id=msg.id,
                title=f"Approve Email to {clean_to}",
                description=f"Subject: {subject}",
                payload={"email_message_id": msg.id, "to": clean_to, "purpose": purpose},
                status=ApprovalStatus.PENDING,
            )
        )

    db.commit()
    db.refresh(msg)
    return msg


def schedule_follow_up(db: Session, application_id: str | None, recruiter_id: str | None, days: int = 6) -> FollowUp:
    due = datetime.now(timezone.utc) + timedelta(days=days)
    fu = FollowUp(
        application_id=application_id,
        recruiter_id=recruiter_id,
        attempt_number=1,
        due_at=due,
        status=FollowUpStatus.SCHEDULED,
    )
    db.add(fu)
    db.commit()
    db.refresh(fu)
    return fu


def process_due_follow_ups(db: Session) -> dict:
    now = datetime.now(timezone.utc)
    due_items = (
        db.query(FollowUp)
        .filter(FollowUp.status == FollowUpStatus.SCHEDULED, FollowUp.due_at <= now)
        .all()
    )
    stopped = 0
    ready = 0
    for fu in due_items:
        # Stop if recruiter opted out or replied
        if fu.recruiter_id:
            rec = db.query(Recruiter).filter(Recruiter.id == fu.recruiter_id).first()
            if rec and rec.do_not_contact:
                fu.status = FollowUpStatus.STOPPED
                fu.stopped_reason = "Recruiter marked do_not_contact"
                stopped += 1
                continue
        if fu.email_thread_id:
            thr = db.query(EmailThread).filter(EmailThread.id == fu.email_thread_id).first()
            if thr and thr.has_reply:
                fu.status = FollowUpStatus.STOPPED
                fu.stopped_reason = "Recruiter replied"
                stopped += 1
                continue
        fu.status = FollowUpStatus.DRAFT_READY
        ready += 1
    db.commit()
    return {"checked": len(due_items), "draft_ready": ready, "stopped": stopped}
