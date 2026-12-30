from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.enums import EligibilityStatus
from app.models.job import Job, JobMatch, JobSource
from app.models.profile import User
from app.schemas import (
    JobCreate,
    JobDetailRead,
    JobMatchRead,
    JobProfileMatchRead,
    JobRead,
    JobResumeMatchRead,
    JobSourceCreate,
    JobSourceRead,
)
from app.services.job_discovery import discover_all_enabled_sources, sync_job_source, upsert_job
from app.services.matching import match_all_active_jobs, match_job_for_user

router = APIRouter(prefix="/api/v1", tags=["Jobs & Matching"])


def _get_user(db: Session) -> User:
    u = db.query(User).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not initialized.")
    return u


def _serialize_match(m: JobMatch | None) -> JobMatchRead | None:
    if not m:
        return None
    return JobMatchRead(
        id=m.id,
        overall_score=m.overall_score,
        classification=m.classification,
        eligibility_status=m.eligibility_status,
        is_fresher_eligible=m.is_fresher_eligible,
        is_2027_grad_eligible=m.is_2027_grad_eligible,
        best_career_profile_id=m.best_career_profile_id,
        best_career_profile_name=m.best_profile.name if m.best_profile else None,
        best_resume_version_id=m.best_resume_version_id,
        best_resume_name=f"{m.best_resume_version.resume.name} ({m.best_resume_version.label})" if m.best_resume_version and m.best_resume_version.resume else None,
        matched_skills=m.matched_skills or [],
        transferable_skills=m.transferable_skills or [],
        missing_skills=m.missing_skills or [],
        eligibility_notes=m.eligibility_notes or [],
        explanation=m.explanation,
        in_review_queue=m.in_review_queue,
    )


def _serialize_job(j: Job) -> JobRead:
    return JobRead(
        id=j.id,
        dedup_key=j.dedup_key,
        external_job_id=j.external_job_id,
        source_name=j.source_name,
        title=j.title,
        company=j.company,
        company_website=j.company_website,
        location=j.location,
        work_arrangement=j.work_arrangement,
        employment_type=j.employment_type,
        salary_raw=j.salary_raw,
        experience_raw=j.experience_raw,
        experience_min_years=j.experience_min_years,
        experience_max_years=j.experience_max_years,
        education_requirements=j.education_requirements,
        graduation_eligibility=j.graduation_eligibility,
        description=j.description,
        application_url=j.application_url,
        category=j.category,
        date_posted=j.date_posted,
        closing_date=j.closing_date,
        last_verified_at=j.last_verified_at,
        status=j.status,
        created_at=j.created_at,
        match_summary=_serialize_match(j.match_summary),
    )


# --- Job Sources ---
@router.get("/job-sources", response_model=list[JobSourceRead])
def list_job_sources(db: Session = Depends(get_db)):
    return db.query(JobSource).order_by(JobSource.source_type, JobSource.name).all()


@router.post("/job-sources", response_model=JobSourceRead, status_code=201)
def create_job_source(payload: JobSourceCreate, db: Session = Depends(get_db)):
    src = JobSource(**payload.model_dump())
    db.add(src)
    db.commit()
    db.refresh(src)
    return src


@router.post("/job-sources/{source_id}/sync")
def sync_single_source(source_id: str, limit: int = 20, db: Session = Depends(get_db)):
    u = _get_user(db)
    src = db.query(JobSource).filter(JobSource.id == source_id).first()
    if not src:
        raise HTTPException(status_code=404, detail="Job source not found.")
    res = sync_job_source(db, src, limit=limit)
    match_res = match_all_active_jobs(db, u)
    return {"discovery": res, "matching": match_res}


@router.post("/jobs/discover")
def run_discovery(limit_per_source: int = 15, db: Session = Depends(get_db)):
    u = _get_user(db)
    res = discover_all_enabled_sources(db, limit_per_source=limit_per_source)
    match_res = match_all_active_jobs(db, u)
    return {"discovery": res, "matching": match_res}


# --- Jobs Feed ---
@router.get("/jobs", response_model=list[JobRead])
def list_jobs(
    q: str | None = None,
    company: str | None = None,
    location: str | None = None,
    category: str | None = None,
    career_profile_id: str | None = None,
    resume_version_id: str | None = None,
    min_score: float | None = None,
    eligibility: EligibilityStatus | None = None,
    fresher_only: bool = False,
    limit: int = Query(default=100, le=300),
    db: Session = Depends(get_db),
):
    query = db.query(Job).outerjoin(JobMatch, Job.id == JobMatch.job_id)
    if q:
        like = f"%{q}%"
        query = query.filter((Job.title.ilike(like)) | (Job.company.ilike(like)) | (Job.description.ilike(like)))
    if company:
        query = query.filter(Job.company.ilike(f"%{company}%"))
    if location:
        query = query.filter(Job.location.ilike(f"%{location}%"))
    if category:
        query = query.filter(Job.category.ilike(f"%{category}%"))
    if career_profile_id:
        query = query.filter(JobMatch.best_career_profile_id == career_profile_id)
    if resume_version_id:
        query = query.filter(JobMatch.best_resume_version_id == resume_version_id)
    if min_score is not None:
        query = query.filter(JobMatch.overall_score >= min_score)
    if eligibility:
        query = query.filter(JobMatch.eligibility_status == eligibility)
    if fresher_only:
        query = query.filter(JobMatch.is_fresher_eligible.is_(True))

    jobs = query.order_by(JobMatch.overall_score.desc().nullslast(), Job.created_at.desc()).limit(limit).all()
    return [_serialize_job(j) for j in jobs]


@router.post("/jobs", response_model=JobDetailRead, status_code=201)
def create_job(payload: JobCreate, db: Session = Depends(get_db)):
    u = _get_user(db)
    job, _ = upsert_job(db, payload.model_dump())
    match_job_for_user(db, job, u)
    return get_job_detail(job.id, db)


@router.get("/jobs/{job_id}", response_model=JobDetailRead)
def get_job_detail(job_id: str, db: Session = Depends(get_db)):
    j = db.query(Job).filter(Job.id == job_id).first()
    if not j:
        raise HTTPException(status_code=404, detail="Job not found.")
    base = _serialize_job(j)
    prof_matches = [
        JobProfileMatchRead(
            id=pm.id,
            career_profile_id=pm.career_profile_id,
            career_profile_name=pm.career_profile.name if pm.career_profile else None,
            score=pm.score,
            role_relevance_score=pm.role_relevance_score,
            keyword_matches=pm.keyword_matches or [],
            explanation=pm.explanation,
        )
        for pm in sorted(j.profile_matches, key=lambda x: x.score, reverse=True)
    ]
    res_matches = [
        JobResumeMatchRead(
            id=rm.id,
            resume_version_id=rm.resume_version_id,
            resume_name=rm.resume_version.resume.name if rm.resume_version and rm.resume_version.resume else None,
            version_label=rm.resume_version.label if rm.resume_version else None,
            total_score=rm.total_score,
            skill_score=rm.skill_score,
            project_score=rm.project_score,
            experience_score=rm.experience_score,
            education_score=rm.education_score,
            role_score=rm.role_score,
            location_score=rm.location_score,
            additional_score=rm.additional_score,
            classification=rm.classification,
            matched_skills=rm.matched_skills or [],
            transferable_skills=rm.transferable_skills or [],
            missing_skills=rm.missing_skills or [],
            explanation=rm.explanation,
            is_selected=rm.is_selected,
            rank=rm.rank,
        )
        for rm in sorted(j.resume_matches, key=lambda x: x.rank)
    ]
    return JobDetailRead(**base.model_dump(), profile_matches=prof_matches, resume_matches=res_matches)


@router.post("/jobs/{job_id}/rematch", response_model=JobDetailRead)
def rematch_job(job_id: str, db: Session = Depends(get_db)):
    u = _get_user(db)
    j = db.query(Job).filter(Job.id == job_id).first()
    if not j:
        raise HTTPException(status_code=404, detail="Job not found.")
    match_job_for_user(db, j, u)
    return get_job_detail(job_id, db)


@router.post("/jobs/rematch-all")
def rematch_all(db: Session = Depends(get_db)):
    u = _get_user(db)
    return match_all_active_jobs(db, u)
