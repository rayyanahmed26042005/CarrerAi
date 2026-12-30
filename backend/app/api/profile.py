import re
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.profile import (
    CareerProfile,
    MasterAchievement,
    MasterCertification,
    MasterEducation,
    MasterExperience,
    MasterProject,
    MasterSkill,
    User,
)
from app.schemas import (
    AchievementCreate,
    AchievementRead,
    CareerProfileCreate,
    CareerProfileRead,
    CareerProfileUpdate,
    CertificationCreate,
    CertificationRead,
    EducationCreate,
    EducationRead,
    ExperienceCreate,
    ExperienceRead,
    ProjectCreate,
    ProjectRead,
    SkillCreate,
    SkillRead,
    UserRead,
    UserUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["Master Profile & Career Profiles"])


def _get_user(db: Session) -> User:
    u = db.query(User).first()
    if not u:
        raise HTTPException(status_code=404, detail="Master user profile not initialized.")
    return u


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "profile"


@router.get("/user", response_model=UserRead)
def get_user(db: Session = Depends(get_db)):
    return _get_user(db)


@router.patch("/user", response_model=UserRead)
def update_user(payload: UserUpdate, db: Session = Depends(get_db)):
    u = _get_user(db)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(u, k, v)
    db.commit()
    db.refresh(u)
    return u


@router.post("/user/automation-pause", response_model=UserRead)
def set_automation_pause(paused: bool, db: Session = Depends(get_db)):
    u = _get_user(db)
    u.automation_paused = paused
    db.commit()
    db.refresh(u)
    return u


# --- Unlimited Career Profiles ---
@router.get("/career-profiles", response_model=list[CareerProfileRead])
def list_career_profiles(include_inactive: bool = True, db: Session = Depends(get_db)):
    u = _get_user(db)
    q = db.query(CareerProfile).filter(CareerProfile.user_id == u.id, CareerProfile.is_deleted.is_(False))
    if not include_inactive:
        q = q.filter(CareerProfile.is_active.is_(True))
    return q.order_by(CareerProfile.priority.desc(), CareerProfile.name.asc()).all()


@router.post("/career-profiles", response_model=CareerProfileRead, status_code=201)
def create_career_profile(payload: CareerProfileCreate, db: Session = Depends(get_db)):
    u = _get_user(db)
    slug = _slugify(payload.slug or payload.name)
    exists = (
        db.query(CareerProfile)
        .filter(CareerProfile.user_id == u.id, CareerProfile.slug == slug, CareerProfile.is_deleted.is_(False))
        .first()
    )
    if exists:
        slug = f"{slug}-{int(datetime.now(timezone.utc).timestamp())}"
    cp = CareerProfile(
        user_id=u.id,
        name=payload.name,
        slug=slug,
        description=payload.description,
        target_roles=payload.target_roles,
        keywords=payload.keywords,
        priority=payload.priority,
        is_active=payload.is_active,
    )
    db.add(cp)
    db.commit()
    db.refresh(cp)
    return cp


@router.patch("/career-profiles/{profile_id}", response_model=CareerProfileRead)
def update_career_profile(profile_id: str, payload: CareerProfileUpdate, db: Session = Depends(get_db)):
    cp = db.query(CareerProfile).filter(CareerProfile.id == profile_id, CareerProfile.is_deleted.is_(False)).first()
    if not cp:
        raise HTTPException(status_code=404, detail="Career profile not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(cp, k, v)
    db.commit()
    db.refresh(cp)
    return cp


@router.delete("/career-profiles/{profile_id}")
def delete_career_profile(profile_id: str, db: Session = Depends(get_db)):
    cp = db.query(CareerProfile).filter(CareerProfile.id == profile_id, CareerProfile.is_deleted.is_(False)).first()
    if not cp:
        raise HTTPException(status_code=404, detail="Career profile not found.")
    cp.is_deleted = True
    cp.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"deleted": True, "id": profile_id}


# --- Master Skills ---
@router.get("/master/skills", response_model=list[SkillRead])
def list_skills(db: Session = Depends(get_db)):
    u = _get_user(db)
    return db.query(MasterSkill).filter(MasterSkill.user_id == u.id, MasterSkill.is_deleted.is_(False)).order_by(MasterSkill.category, MasterSkill.name).all()


@router.post("/master/skills", response_model=SkillRead, status_code=201)
def create_skill(payload: SkillCreate, db: Session = Depends(get_db)):
    u = _get_user(db)
    norm = payload.name.strip().lower()
    existing = db.query(MasterSkill).filter(MasterSkill.user_id == u.id, MasterSkill.normalized_name == norm).first()
    if existing:
        existing.is_deleted = False
        existing.name = payload.name.strip()
        existing.category = payload.category
        existing.proficiency = payload.proficiency
        existing.source = payload.source
        existing.verification_status = payload.verification_status
        db.commit()
        db.refresh(existing)
        return existing
    sk = MasterSkill(
        user_id=u.id,
        name=payload.name.strip(),
        normalized_name=norm,
        category=payload.category,
        proficiency=payload.proficiency,
        years_experience=payload.years_experience,
        source=payload.source,
        verification_status=payload.verification_status,
    )
    db.add(sk)
    db.commit()
    db.refresh(sk)
    return sk


@router.delete("/master/skills/{skill_id}")
def delete_skill(skill_id: str, db: Session = Depends(get_db)):
    sk = db.query(MasterSkill).filter(MasterSkill.id == skill_id).first()
    if not sk:
        raise HTTPException(status_code=404, detail="Skill not found.")
    sk.is_deleted = True
    sk.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"deleted": True, "id": skill_id}


# --- Master Projects ---
@router.get("/master/projects", response_model=list[ProjectRead])
def list_projects(db: Session = Depends(get_db)):
    u = _get_user(db)
    return db.query(MasterProject).filter(MasterProject.user_id == u.id, MasterProject.is_deleted.is_(False)).order_by(MasterProject.created_at.desc()).all()


@router.post("/master/projects", response_model=ProjectRead, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    u = _get_user(db)
    proj = MasterProject(user_id=u.id, **payload.model_dump())
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return proj


@router.delete("/master/projects/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db)):
    proj = db.query(MasterProject).filter(MasterProject.id == project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    proj.is_deleted = True
    proj.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"deleted": True, "id": project_id}


# --- Experience, Education, Achievements, Certifications ---
@router.get("/master/experience", response_model=list[ExperienceRead])
def list_experience(db: Session = Depends(get_db)):
    u = _get_user(db)
    return db.query(MasterExperience).filter(MasterExperience.user_id == u.id, MasterExperience.is_deleted.is_(False)).all()


@router.post("/master/experience", response_model=ExperienceRead, status_code=201)
def create_experience(payload: ExperienceCreate, db: Session = Depends(get_db)):
    u = _get_user(db)
    obj = MasterExperience(user_id=u.id, **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/master/education", response_model=list[EducationRead])
def list_education(db: Session = Depends(get_db)):
    u = _get_user(db)
    return db.query(MasterEducation).filter(MasterEducation.user_id == u.id, MasterEducation.is_deleted.is_(False)).all()


@router.post("/master/education", response_model=EducationRead, status_code=201)
def create_education(payload: EducationCreate, db: Session = Depends(get_db)):
    u = _get_user(db)
    obj = MasterEducation(user_id=u.id, **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/master/achievements", response_model=list[AchievementRead])
def list_achievements(db: Session = Depends(get_db)):
    u = _get_user(db)
    return db.query(MasterAchievement).filter(MasterAchievement.user_id == u.id, MasterAchievement.is_deleted.is_(False)).all()


@router.post("/master/achievements", response_model=AchievementRead, status_code=201)
def create_achievement(payload: AchievementCreate, db: Session = Depends(get_db)):
    u = _get_user(db)
    obj = MasterAchievement(user_id=u.id, **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/master/certifications", response_model=list[CertificationRead])
def list_certifications(db: Session = Depends(get_db)):
    u = _get_user(db)
    return db.query(MasterCertification).filter(MasterCertification.user_id == u.id, MasterCertification.is_deleted.is_(False)).all()


@router.post("/master/certifications", response_model=CertificationRead, status_code=201)
def create_certification(payload: CertificationCreate, db: Session = Depends(get_db)):
    u = _get_user(db)
    obj = MasterCertification(user_id=u.id, **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj
