"""Application preparation service with deduplication and human-in-the-loop approval creation."""
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.enums import ApplicationStatus, ApprovalStatus, ApprovalType
from app.models.job import Job
from app.models.ops import Approval
from app.models.profile import User
from app.services.llm import llm_service


def prepare_application(
    db: Session,
    user: User,
    job: Job,
    career_profile_id: str | None = None,
    resume_version_id: str | None = None,
    notes: str | None = None,
) -> tuple[Application, bool]:
    """Creates or updates an application draft strictly preventing duplicates per (user_id, job_id)."""
    existing = (
        db.query(Application)
        .filter(Application.user_id == user.id, Application.job_id == job.id)
        .first()
    )
    if existing:
        return existing, False

    match = job.match_summary
    chosen_profile_id = career_profile_id or (match.best_career_profile_id if match else None)
    chosen_resume_id = resume_version_id or (match.best_resume_version_id if match else None)

    prepared_answers = {
        "full_name": user.full_name,
        "email": user.email or "",
        "phone": user.phone or "",
        "college": user.college,
        "degree": user.degree,
        "graduation_year": str(user.graduation_year),
        "current_location": user.primary_location,
        "preferred_locations": ", ".join(user.preferred_locations or []),
        "experience_level": user.experience_level,
        "linkedin_url": user.linkedin_url or "",
        "github_url": user.github_url or "",
        "work_authorization_india": "Verify before submission",
        "why_this_role": llm_service.generate_text(
            prompt=(
                f"Write a truthful 2-sentence answer to 'Why are you interested in {job.title} at {job.company}?' "
                f"for {user.full_name}, {user.degree} at {user.college} (grad {user.graduation_year})."
            ),
            fallback=(
                f"As a final-year {user.degree} student at {user.college} graduating in {user.graduation_year}, "
                f"I am excited to contribute to {job.company} in the {job.title} role while applying my verified "
                f"engineering projects and continuing to grow."
            ),
        ),
    }

    fallback_cover = (
        f"Dear {job.company} Hiring Team,\n\n"
        f"I am writing to express my interest in the {job.title} position at {job.company}. "
        f"I am a final-year {user.degree} undergraduate at {user.college}, graduating in {user.graduation_year}. "
        f"I am seeking entry-level engineering opportunities in {', '.join(user.preferred_locations or ['Hyderabad'])}.\n\n"
        f"I would welcome the opportunity to discuss how my academic background and projects align with your team.\n\n"
        f"Best regards,\n{user.full_name}"
    )

    now = datetime.now(timezone.utc)
    app = Application(
        user_id=user.id,
        job_id=job.id,
        career_profile_id=chosen_profile_id,
        resume_version_id=chosen_resume_id,
        status=ApplicationStatus.APPROVAL_PENDING,
        prepared_answers=prepared_answers,
        cover_letter=fallback_cover,
        notes=notes,
        last_status_change_at=now,
    )
    db.add(app)
    db.flush()

    # Always require approval before final submission
    approval = Approval(
        approval_type=ApprovalType.APPLICATION_SUBMIT,
        entity_type="application",
        entity_id=app.id,
        title=f"Approve Application: {job.company} — {job.title}",
        description=f"Review prepared answers, selected resume version, and declarations before submitting at {job.application_url}.",
        payload={"job_id": job.id, "application_id": app.id, "application_url": job.application_url},
        status=ApprovalStatus.PENDING,
    )
    db.add(approval)
    db.commit()
    db.refresh(app)
    return app, True
