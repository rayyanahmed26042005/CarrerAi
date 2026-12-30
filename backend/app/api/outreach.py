from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.enums import EmailStatus
from app.models.job import Job
from app.models.outreach import EmailMessage, FollowUp, Recruiter, RecruiterSource
from app.models.profile import CareerProfile, User
from app.models.resume import ResumeVersion
from app.schemas import EmailDraftRequest, EmailMessageRead, FollowUpRead, RecruiterCreate, RecruiterRead
from app.services.gmail_service import gmail_service
from app.services.outreach import draft_outreach_email, process_due_follow_ups

router = APIRouter(prefix="/api/v1", tags=["Recruiter Outreach & Gmail"])


def _get_user(db: Session) -> User:
    u = db.query(User).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not initialized.")
    return u


def _serialize_recruiter(r: Recruiter) -> RecruiterRead:
    return RecruiterRead(
        id=r.id,
        full_name=r.full_name,
        title=r.title,
        company=r.company,
        email=r.email,
        linkedin_url=r.linkedin_url,
        confidence_score=r.confidence_score,
        is_verified=r.is_verified,
        do_not_contact=r.do_not_contact,
        suppression_reason=r.suppression_reason,
        last_verified_at=r.last_verified_at,
        sources=[
            {
                "id": s.id,
                "source_url": s.source_url,
                "source_type": s.source_type,
                "evidence_snippet": s.evidence_snippet,
                "verified_at": s.verified_at.isoformat() if s.verified_at else None,
            }
            for s in r.sources
        ],
    )


@router.get("/recruiters", response_model=list[RecruiterRead])
def list_recruiters(db: Session = Depends(get_db)):
    rows = db.query(Recruiter).order_by(Recruiter.created_at.desc()).all()
    return [_serialize_recruiter(r) for r in rows]


@router.post("/recruiters", response_model=RecruiterRead, status_code=201)
def create_recruiter(payload: RecruiterCreate, db: Session = Depends(get_db)):
    email = payload.email.strip().lower() if payload.email else None
    rec = Recruiter(
        full_name=payload.full_name.strip(),
        title=payload.title,
        company=payload.company.strip(),
        email=email,
        linkedin_url=payload.linkedin_url,
        confidence_score=payload.confidence_score,
        is_verified=bool(payload.source_url),
        last_verified_at=datetime.now(timezone.utc),
    )
    db.add(rec)
    db.flush()
    db.add(
        RecruiterSource(
            recruiter_id=rec.id,
            source_url=payload.source_url,
            source_type=payload.source_type,
            evidence_snippet=payload.evidence_snippet,
            verified_at=datetime.now(timezone.utc),
        )
    )
    db.commit()
    db.refresh(rec)
    return _serialize_recruiter(rec)


@router.post("/recruiters/{recruiter_id}/suppress", response_model=RecruiterRead)
def toggle_suppression(recruiter_id: str, do_not_contact: bool = True, reason: str = "User opted out", db: Session = Depends(get_db)):
    rec = db.query(Recruiter).filter(Recruiter.id == recruiter_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recruiter not found.")
    rec.do_not_contact = do_not_contact
    rec.suppression_reason = reason if do_not_contact else None
    db.commit()
    db.refresh(rec)
    return _serialize_recruiter(rec)


@router.get("/emails", response_model=list[EmailMessageRead])
def list_emails(db: Session = Depends(get_db)):
    return db.query(EmailMessage).order_by(EmailMessage.created_at.desc()).all()


@router.post("/emails/draft", response_model=EmailMessageRead, status_code=201)
def create_email_draft(payload: EmailDraftRequest, db: Session = Depends(get_db)):
    u = _get_user(db)
    rec = db.query(Recruiter).filter(Recruiter.id == payload.recruiter_id).first() if payload.recruiter_id else None
    job = db.query(Job).filter(Job.id == payload.job_id).first() if payload.job_id else None
    prof = db.query(CareerProfile).filter(CareerProfile.id == payload.career_profile_id).first() if payload.career_profile_id else None
    ver = db.query(ResumeVersion).filter(ResumeVersion.id == payload.resume_version_id).first() if payload.resume_version_id else None
    return draft_outreach_email(
        db,
        u,
        to_email=payload.to_email,
        purpose=payload.purpose,
        recruiter=rec,
        job=job,
        career_profile=prof,
        resume_version=ver,
        custom_note=payload.custom_note,
    )


@router.post("/emails/{message_id}/push-gmail-draft")
def push_to_gmail_draft(message_id: str, db: Session = Depends(get_db)):
    msg = db.query(EmailMessage).filter(EmailMessage.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Email message not found.")
    res = gmail_service.create_draft(msg.to_email, msg.subject, msg.body)
    if res.get("ok") and res.get("draft_id"):
        msg.gmail_draft_id = res["draft_id"]
        msg.status = EmailStatus.DRAFT
        db.commit()
    return res


@router.get("/follow-ups", response_model=list[FollowUpRead])
def list_follow_ups(db: Session = Depends(get_db)):
    return db.query(FollowUp).order_by(FollowUp.due_at.asc()).all()


@router.post("/follow-ups/check")
def check_follow_ups(db: Session = Depends(get_db)):
    return process_due_follow_ups(db)
