from datetime import datetime, timezone
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.application import Application
from app.models.enums import VerificationStatus
from app.models.job import Job, JobResumeMatch
from app.models.profile import MasterProject, MasterSkill, User
from app.models.resume import (
    ProfileResumeMapping,
    Resume,
    ResumeGenerationHistory,
    ResumeProject,
    ResumeSkill,
    ResumeVersion,
)
from app.schemas import (
    ProjectRead,
    ResumeCreate,
    ResumeRead,
    ResumeVersionCreate,
    ResumeVersionDetail,
    ResumeVersionRead,
    SkillRead,
)
from app.services.ats_engine import optimize_resume_for_job
from app.services.resume_generator import export_version_artifacts, tailor_resume_for_job
from app.services.resume_parser import extract_text_from_file, parse_resume_text, save_original_file

router = APIRouter(prefix="/api/v1/resumes", tags=["Resume Studio"])


def _get_user(db: Session) -> User:
    u = db.query(User).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not initialized.")
    return u


def _serialize_version(v: ResumeVersion) -> ResumeVersionDetail:
    skills = [
        SkillRead.model_validate(lnk.skill)
        for lnk in sorted(v.skill_links, key=lambda x: x.display_order)
        if lnk.skill and not lnk.skill.is_deleted
    ]
    projects = [
        ProjectRead.model_validate(lnk.project)
        for lnk in sorted(v.project_links, key=lambda x: x.display_order)
        if lnk.project and not lnk.project.is_deleted
    ]
    return ResumeVersionDetail(
        id=v.id,
        resume_id=v.resume_id,
        version_number=v.version_number,
        label=v.label,
        summary=v.summary,
        layout_template=v.layout_template,
        pdf_path=v.pdf_path,
        docx_path=v.docx_path,
        tex_path=v.tex_path,
        is_tailored=v.is_tailored,
        is_approved=v.is_approved,
        source_job_id=v.source_job_id,
        ats_score=v.ats_score,
        created_at=v.created_at,
        updated_at=v.updated_at,
        skills=skills,
        projects=projects,
        content_json=v.content_json or {},
    )


def _serialize_resume(db: Session, r: Resume) -> ResumeRead:
    active_versions = sorted([v for v in r.versions if not v.is_deleted], key=lambda x: x.version_number, reverse=True)
    latest = _serialize_version(active_versions[0]) if active_versions else None
    v_ids = [v.id for v in active_versions]
    matched_count = (
        db.query(JobResumeMatch)
        .filter(JobResumeMatch.resume_version_id.in_(v_ids), JobResumeMatch.is_selected.is_(True))
        .count()
        if v_ids
        else 0
    )
    apps_count = (
        db.query(Application).filter(Application.resume_version_id.in_(v_ids)).count() if v_ids else 0
    )
    return ResumeRead(
        id=r.id,
        name=r.name,
        description=r.description,
        target_role=r.target_role,
        is_original=r.is_original,
        original_filename=r.original_filename,
        original_file_type=r.original_file_type,
        is_active=r.is_active,
        created_at=r.created_at,
        updated_at=r.updated_at,
        career_profile_ids=[m.career_profile_id for m in r.profile_mappings],
        latest_version=latest,
        version_count=len(active_versions),
        matched_jobs_count=matched_count,
        applications_count=apps_count,
    )


@router.get("", response_model=list[ResumeRead])
def list_resumes(db: Session = Depends(get_db)):
    u = _get_user(db)
    rows = db.query(Resume).filter(Resume.user_id == u.id, Resume.is_deleted.is_(False)).order_by(Resume.updated_at.desc()).all()
    return [_serialize_resume(db, r) for r in rows]


@router.post("", response_model=ResumeRead, status_code=201)
def create_resume(payload: ResumeCreate, db: Session = Depends(get_db)):
    u = _get_user(db)
    res = Resume(
        user_id=u.id,
        name=payload.name,
        description=payload.description,
        target_role=payload.target_role,
        is_original=False,
    )
    db.add(res)
    db.flush()

    for pid in payload.career_profile_ids:
        db.add(ProfileResumeMapping(career_profile_id=pid, resume_id=res.id, is_primary=False))

    ver = ResumeVersion(
        resume_id=res.id,
        version_number=1,
        label="v1",
        summary=payload.summary,
        layout_template=payload.layout_template,
        is_tailored=False,
        is_approved=True,
    )
    db.add(ver)
    db.flush()

    for idx, sid in enumerate(payload.skill_ids):
        if db.query(MasterSkill).filter(MasterSkill.id == sid).first():
            db.add(ResumeSkill(resume_version_id=ver.id, skill_id=sid, display_order=idx))
    for idx, prid in enumerate(payload.project_ids):
        if db.query(MasterProject).filter(MasterProject.id == prid).first():
            db.add(ResumeProject(resume_version_id=ver.id, project_id=prid, display_order=idx))

    db.commit()
    db.refresh(ver)
    export_version_artifacts(db, u, ver)
    db.refresh(res)
    return _serialize_resume(db, res)


@router.post("/upload", response_model=ResumeRead, status_code=201)
async def upload_resume(
    file: UploadFile = File(...),
    name: str = Form(...),
    target_role: str = Form(""),
    career_profile_id: str = Form(""),
    db: Session = Depends(get_db),
):
    u = _get_user(db)
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    saved_path, file_hash, ext = save_original_file(file.filename or "resume.pdf", content)
    raw_text = extract_text_from_file(saved_path, ext)
    parsed = parse_resume_text(raw_text)

    res = Resume(
        user_id=u.id,
        name=name.strip(),
        description=f"Original uploaded file: {file.filename}",
        target_role=target_role.strip() or None,
        is_original=True,
        original_filename=file.filename,
        original_file_path=saved_path,
        original_file_hash=file_hash,
        original_file_type=ext,
    )
    db.add(res)
    db.flush()

    if career_profile_id.strip():
        db.add(ProfileResumeMapping(career_profile_id=career_profile_id.strip(), resume_id=res.id, is_primary=True))

    ver = ResumeVersion(
        resume_id=res.id,
        version_number=1,
        label="Original v1",
        summary=parsed.get("summary_hint") or None,
        raw_extracted_text=raw_text,
        is_tailored=False,
        is_approved=True,
        content_json={"parsed_hints": parsed},
    )
    db.add(ver)
    db.flush()

    # Add detected skills to master_skills (marked PARSED_PENDING_REVIEW) and link them
    for idx, sk_name in enumerate(parsed.get("detected_skills", [])):
        norm = sk_name.lower()
        sk = db.query(MasterSkill).filter(MasterSkill.user_id == u.id, MasterSkill.normalized_name == norm).first()
        if not sk:
            sk = MasterSkill(
                user_id=u.id,
                name=sk_name,
                normalized_name=norm,
                category="Extracted",
                proficiency="Mentioned in Resume",
                source=f"Uploaded resume: {file.filename}",
                verification_status=VerificationStatus.PARSED_PENDING_REVIEW,
            )
            db.add(sk)
            db.flush()
        db.add(ResumeSkill(resume_version_id=ver.id, skill_id=sk.id, display_order=idx))

    db.commit()
    db.refresh(res)
    return _serialize_resume(db, res)


@router.get("/{resume_id}/versions", response_model=list[ResumeVersionDetail])
def list_versions(resume_id: str, db: Session = Depends(get_db)):
    r = db.query(Resume).filter(Resume.id == resume_id, Resume.is_deleted.is_(False)).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found.")
    return [_serialize_version(v) for v in sorted(r.versions, key=lambda x: x.version_number, reverse=True) if not v.is_deleted]


@router.post("/{resume_id}/versions", response_model=ResumeVersionDetail, status_code=201)
def create_version(resume_id: str, payload: ResumeVersionCreate, db: Session = Depends(get_db)):
    u = _get_user(db)
    r = db.query(Resume).filter(Resume.id == resume_id, Resume.is_deleted.is_(False)).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found.")
    max_num = max([v.version_number for v in r.versions] or [0])
    ver = ResumeVersion(
        resume_id=r.id,
        version_number=max_num + 1,
        label=payload.label,
        summary=payload.summary,
        layout_template=payload.layout_template,
        is_tailored=False,
        is_approved=payload.is_approved,
    )
    db.add(ver)
    db.flush()
    for idx, sid in enumerate(payload.skill_ids):
        db.add(ResumeSkill(resume_version_id=ver.id, skill_id=sid, display_order=idx))
    for idx, prid in enumerate(payload.project_ids):
        db.add(ResumeProject(resume_version_id=ver.id, project_id=prid, display_order=idx))
    db.commit()
    db.refresh(ver)
    export_version_artifacts(db, u, ver)
    return _serialize_version(ver)


@router.post("/tailor/{job_id}", response_model=ResumeVersionDetail, status_code=201)
def tailor_for_job(job_id: str, base_version_id: str | None = None, db: Session = Depends(get_db)):
    u = _get_user(db)
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    base_ver = db.query(ResumeVersion).filter(ResumeVersion.id == base_version_id).first() if base_version_id else None
    new_ver, _ = tailor_resume_for_job(db, u, job, base_version=base_ver)
    return _serialize_version(new_ver)


@router.post("/ats-optimize/{job_id}", status_code=201)
def ats_optimize_for_job(
    job_id: str,
    base_version_id: str | None = None,
    fetch_web: bool = False,
    db: Session = Depends(get_db),
):
    u = _get_user(db)
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    base_ver = db.query(ResumeVersion).filter(ResumeVersion.id == base_version_id).first() if base_version_id else None
    return optimize_resume_for_job(db, u, job, base_version=base_ver, fetch_web=fetch_web)


@router.get("/generation-history")
def list_generation_history(db: Session = Depends(get_db)):
    rows = db.query(ResumeGenerationHistory).order_by(ResumeGenerationHistory.created_at.desc()).limit(100).all()
    return [
        {
            "id": h.id,
            "resume_version_id": h.resume_version_id,
            "source_version_id": h.source_version_id,
            "job_id": h.job_id,
            "llm_provider": h.llm_provider,
            "model_name": h.model_name,
            "rationale": h.rationale,
            "diff_summary": h.diff_summary,
            "approved": h.approved,
            "created_at": h.created_at.isoformat(),
        }
        for h in rows
    ]


@router.patch("/versions/{version_id}", response_model=ResumeVersionRead)
def update_version_manual(
    version_id: str,
    label: str | None = None,
    summary: str | None = None,
    db: Session = Depends(get_db),
):
    u = _get_user(db)
    ver = db.query(ResumeVersion).filter(ResumeVersion.id == version_id).first()
    if not ver:
        raise HTTPException(status_code=404, detail="Resume version not found.")
    if label is not None:
        ver.label = label
    if summary is not None:
        ver.summary = summary
    db.commit()
    db.refresh(ver)
    export_version_artifacts(db, u, ver)
    return ver


@router.post("/versions/{version_id}/approve", response_model=ResumeVersionRead)
def approve_version(version_id: str, db: Session = Depends(get_db)):
    ver = db.query(ResumeVersion).filter(ResumeVersion.id == version_id).first()
    if not ver:
        raise HTTPException(status_code=404, detail="Resume version not found.")
    ver.is_approved = True
    hist = db.query(ResumeGenerationHistory).filter(ResumeGenerationHistory.resume_version_id == version_id).first()
    if hist:
        hist.approved = True
    db.commit()
    db.refresh(ver)
    return ver


@router.get("/versions/{version_id}/download/{fmt}")
def download_version(version_id: str, fmt: str, db: Session = Depends(get_db)):
    u = _get_user(db)
    ver = db.query(ResumeVersion).filter(ResumeVersion.id == version_id).first()
    if not ver:
        raise HTTPException(status_code=404, detail="Resume version not found.")
    fmt_l = fmt.lower()
    if fmt_l not in {"pdf", "docx", "tex"}:
        raise HTTPException(status_code=400, detail="Supported formats: pdf, docx, tex")
    path_str = getattr(ver, f"{fmt_l}_path", None)
    if not path_str or not Path(path_str).exists():
        ver = export_version_artifacts(db, u, ver)
        path_str = getattr(ver, f"{fmt_l}_path", None)
    if not path_str or not Path(path_str).exists():
        raise HTTPException(status_code=404, detail="Artifact not found.")
    return FileResponse(path_str, filename=Path(path_str).name)


@router.delete("/{resume_id}")
def delete_resume(resume_id: str, db: Session = Depends(get_db)):
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found.")
    r.is_deleted = True
    r.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"deleted": True, "id": resume_id}
