from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.application import Application
from app.models.enums import ApplicationStatus
from app.models.job import Job
from app.models.profile import User
from app.schemas import ApplicationCreate, ApplicationRead, ApplicationUpdate
from app.services.application import prepare_application
from app.services.safety import consume_quota

router = APIRouter(prefix="/api/v1/applications", tags=["Applications Pipeline"])


def _get_user(db: Session) -> User:
    u = db.query(User).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not initialized.")
    return u


def _serialize_app(a: Application) -> ApplicationRead:
    return ApplicationRead(
        id=a.id,
        job_id=a.job_id,
        job_title=a.job.title if a.job else None,
        company=a.job.company if a.job else None,
        location=a.job.location if a.job else None,
        application_url=a.job.application_url if a.job else None,
        career_profile_id=a.career_profile_id,
        career_profile_name=a.career_profile.name if a.career_profile else None,
        resume_version_id=a.resume_version_id,
        resume_label=f"{a.resume_version.resume.name} ({a.resume_version.label})" if a.resume_version and a.resume_version.resume else None,
        status=a.status,
        prepared_answers=a.prepared_answers or {},
        cover_letter=a.cover_letter,
        notes=a.notes,
        applied_at=a.applied_at,
        last_status_change_at=a.last_status_change_at,
        external_reference=a.external_reference,
        created_at=a.created_at,
        updated_at=a.updated_at,
    )


@router.get("", response_model=list[ApplicationRead])
def list_applications(status: ApplicationStatus | None = None, db: Session = Depends(get_db)):
    q = db.query(Application)
    if status:
        q = q.filter(Application.status == status)
    rows = q.order_by(Application.updated_at.desc()).all()
    return [_serialize_app(a) for a in rows]


@router.post("/prepare", response_model=ApplicationRead, status_code=201)
def create_prepared_application(payload: ApplicationCreate, db: Session = Depends(get_db)):
    u = _get_user(db)
    job = db.query(Job).filter(Job.id == payload.job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    app, created = prepare_application(
        db,
        u,
        job,
        career_profile_id=payload.career_profile_id,
        resume_version_id=payload.resume_version_id,
        notes=payload.notes,
    )
    if created:
        consume_quota(db, "applications_prepared")
    return _serialize_app(app)


@router.patch("/{application_id}", response_model=ApplicationRead)
def update_application(application_id: str, payload: ApplicationUpdate, db: Session = Depends(get_db)):
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found.")
    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] != app.status:
        app.last_status_change_at = datetime.now(timezone.utc)
        if data["status"] == ApplicationStatus.SUBMITTED and not app.applied_at:
            app.applied_at = datetime.now(timezone.utc)
            consume_quota(db, "applications_submitted")
    for k, v in data.items():
        setattr(app, k, v)
    db.commit()
    db.refresh(app)
    return _serialize_app(app)
