"""Deterministic 100-point job matching & eligibility engine.
Dynamically evaluates EVERY active career profile and EVERY active resume version.
"""
import re
from typing import Any
from sqlalchemy.orm import Session

from app.models.enums import EligibilityStatus, JobStatus, MatchClassification
from app.models.job import Job, JobMatch, JobProfileMatch, JobResumeMatch
from app.models.profile import (
    CareerProfile,
    MasterAchievement,
    MasterCertification,
    MasterExperience,
    MasterSkill,
    User,
)
from app.models.resume import Resume, ResumeVersion
from app.services.filters import is_location_allowed, is_role_allowed, is_salary_allowed

# Skill transferability graph (never claims proficiency; flags as "transferable")
TRANSFER_MAP: dict[str, set[str]] = {
    "cuda": {"c++", "pytorch", "tensorflow", "onnx"},
    "tensorrt": {"onnx", "onnx runtime", "pytorch", "quantization", "tensorflow lite"},
    "hexagon npu": {"onnx", "quantization", "edge ai", "on-device ai", "android ndk", "c++"},
    "qnn": {"onnx", "quantization", "edge ai", "on-device ai", "c++"},
    "qualcomm ai engine": {"onnx", "quantization", "edge ai", "on-device ai", "android ndk"},
    "kubernetes": {"docker", "linux", "ci/cd"},
    "fastapi": {"python", "flask", "django", "rest api"},
    "django": {"python", "fastapi", "flask", "rest api"},
    "spring boot": {"java", "rest api", "microservices"},
    "langgraph": {"langchain", "llm", "rag", "python"},
    "langchain": {"langgraph", "llm", "rag", "python"},
    "mysql": {"postgresql", "sql"},
    "postgresql": {"mysql", "sql"},
    "next.js": {"react", "typescript", "javascript"},
    "react": {"typescript", "javascript", "next.js"},
    "rtos": {"c", "c++", "embedded systems", "arm"},
    "freertos": {"rtos", "c", "c++", "embedded systems"},
}


def classify_score(score: float) -> MatchClassification:
    if score >= 85:
        return MatchClassification.EXCELLENT
    if score >= 70:
        return MatchClassification.STRONG
    if score >= 55:
        return MatchClassification.POTENTIAL
    return MatchClassification.LOW_PRIORITY


def evaluate_eligibility(job: Job, user: User) -> tuple[EligibilityStatus, bool, bool, list[str]]:
    notes: list[str] = []
    text = f"{job.title} {job.description} {job.experience_raw or ''}".lower()

    if job.status in {JobStatus.EXPIRED, JobStatus.CLOSED, JobStatus.DUPLICATE, JobStatus.REJECTED}:
        return EligibilityStatus.INELIGIBLE, False, False, [f"Job status is {job.status.value}."]

    # HARD location filter: Hyderabad/Telangana OR Remote ONLY
    loc_ok, loc_reason = is_location_allowed(job.location, job.work_arrangement)
    if not loc_ok:
        return EligibilityStatus.INELIGIBLE, False, False, [loc_reason]

    # HARD role filter: Must match Rayyan's 5 engineering career profiles & fresher/intern level
    role_ok, role_reason = is_role_allowed(job.title)
    if not role_ok:
        return EligibilityStatus.INELIGIBLE, False, False, [role_reason]

    # Salary floor: >= 6 LPA when explicitly disclosed (undisclosed CTC & internship stipends allowed)
    sal_ok, sal_reason = is_salary_allowed(job.salary_raw, min_lpa=6.0)
    if not sal_ok:
        return EligibilityStatus.INELIGIBLE, False, False, [sal_reason]

    is_fresher_eligible = True
    is_2027_eligible = True

    if job.experience_min_years is not None:
        if job.experience_min_years >= 3:
            is_fresher_eligible = False
            notes.append(f"Requires {job.experience_min_years}+ years experience (fresher ineligible).")
        elif job.experience_min_years >= 1.5:
            notes.append(f"Mentions {job.experience_min_years}+ years experience (borderline for fresher).")

    # Check hard graduation year restrictions
    grad_years = [int(y) for y in re.findall(r"\b(202[0-9])\b", text)]
    if grad_years and user.graduation_year not in grad_years and any(k in text for k in ["batch", "graduat", "class of", "passout"]):
        if max(grad_years) < user.graduation_year:
            is_2027_eligible = False
            notes.append(f"Targets graduation batch {sorted(set(grad_years))}; user graduates {user.graduation_year}.")

    # Work authorization restriction check
    if any(k in text for k in ["us citizen only", "u.s. citizen only", "security clearance required", "active ts/sci"]):
        notes.append("Contains US citizenship/security clearance restriction.")
        return EligibilityStatus.INELIGIBLE, False, is_2027_eligible, notes

    if not is_fresher_eligible or not is_2027_eligible:
        return EligibilityStatus.INELIGIBLE, is_fresher_eligible, is_2027_eligible, notes

    if job.experience_min_years is not None and job.experience_min_years >= 1.5:
        return EligibilityStatus.BORDERLINE, True, True, notes

    if not notes:
        notes.append("No hard eligibility blockers detected for fresher / 2027 graduate.")
    return EligibilityStatus.ELIGIBLE, True, True, notes


def score_location(job: Job, user: User) -> float:
    loc = f"{job.location or ''} {job.work_arrangement or ''}".lower()
    if not loc.strip():
        return 2.5
    if "hyderabad" in loc:
        return 5.0
    if "remote" in loc and any(k in loc for k in ["india", "global", "worldwide", "anywhere", "apac", "remote"]):
        # Prefer pure remote / remote India; exclude US-only/EU-only remote
        if any(r in loc for r in ["us only", "usa only", "united states only", "uk only", "eu only", "canada only"]):
            return 0.5
        return 5.0
    # Strict preference: Hyderabad or complete Remote only
    return 0.5


def score_experience(job: Job) -> float:
    if job.experience_min_years is None:
        return 14.0  # Unspecified — neutral favorable for software entry roles
    if job.experience_min_years <= 1:
        return 20.0
    if job.experience_min_years <= 2:
        return 14.0
    if job.experience_min_years <= 3:
        return 8.0
    return 2.0


def score_education(job: Job, user: User) -> float:
    text = f"{job.description} {job.education_requirements or ''}".lower()
    score = 7.0
    if any(k in text for k in ["b.tech", "btech", "b.e", "bachelor", "computer science", "information technology", "engineering"]):
        score = 9.0
    if str(user.graduation_year) in text or "fresher" in text or "new grad" in text or "intern" in text:
        score = 10.0
    if "phd required" in text or "master's required" in text or "masters required" in text:
        score = 3.0
    return score


def score_profile_against_job(job: Job, profile: CareerProfile) -> tuple[float, float, list[str], str]:
    job_text = f"{job.title} {job.category or ''} {job.description}".lower()
    title_low = job.title.lower()

    role_hit = any(r.lower() in title_low for r in (profile.target_roles or []))
    kw_hits = [kw for kw in (profile.keywords or []) if kw.lower() in job_text]
    kw_ratio = len(kw_hits) / max(1, len(profile.keywords or []))

    role_score = 10.0 if role_hit else min(9.0, round(kw_ratio * 12.0, 2))
    total_profile_score = round(min(100.0, (45.0 if role_hit else 20.0) + kw_ratio * 55.0), 2)
    explanation = (
        f"Profile '{profile.name}': "
        + ("direct target role title match; " if role_hit else "")
        + f"{len(kw_hits)}/{len(profile.keywords or [])} keyword matches ({', '.join(kw_hits[:6]) or 'none'})."
    )
    return total_profile_score, round(role_score, 2), kw_hits, explanation


def match_job_for_user(db: Session, job: Job, user: User) -> JobMatch:
    """Evaluates job against Master Profile, ALL active CareerProfiles, and ALL active ResumeVersions."""
    profiles = (
        db.query(CareerProfile)
        .filter(CareerProfile.user_id == user.id, CareerProfile.is_deleted.is_(False), CareerProfile.is_active.is_(True))
        .all()
    )
    active_resumes = (
        db.query(Resume)
        .filter(Resume.user_id == user.id, Resume.is_deleted.is_(False), Resume.is_active.is_(True))
        .all()
    )
    resume_versions: list[ResumeVersion] = []
    for res in active_resumes:
        for v in res.versions:
            if not v.is_deleted:
                resume_versions.append(v)

    master_skills = (
        db.query(MasterSkill)
        .filter(MasterSkill.user_id == user.id, MasterSkill.is_deleted.is_(False))
        .all()
    )
    master_skill_set = {s.normalized_name for s in master_skills}

    exp_count = db.query(MasterExperience).filter(MasterExperience.user_id == user.id, MasterExperience.is_deleted.is_(False)).count()
    cert_count = db.query(MasterCertification).filter(MasterCertification.user_id == user.id, MasterCertification.is_deleted.is_(False)).count()
    ach_count = db.query(MasterAchievement).filter(MasterAchievement.user_id == user.id, MasterAchievement.is_deleted.is_(False)).count()
    additional_score = min(5.0, (2.0 if exp_count > 0 else 0.0) + (1.5 if cert_count > 0 else 0.0) + (1.5 if ach_count > 0 else 0.0))

    # Required skills extracted for this job
    req_skills = [r.value for r in job.requirements if r.requirement_type in {"required_skill", "preferred_skill"}]
    # Deduplicate preserving casing
    seen_req = set()
    unique_req_skills = []
    for sk in req_skills:
        if sk.lower() not in seen_req:
            seen_req.add(sk.lower())
            unique_req_skills.append(sk)

    eligibility_status, is_fresher, is_2027, elig_notes = evaluate_eligibility(job, user)
    exp_score = score_experience(job)
    edu_score = score_education(job, user)
    loc_score = score_location(job, user)

    # 1. Evaluate ALL career profiles
    db.query(JobProfileMatch).filter(JobProfileMatch.job_id == job.id).delete()
    best_profile: CareerProfile | None = None
    best_profile_score = -1.0
    best_role_score = 5.0
    for prof in profiles:
        p_score, r_score, kw_hits, p_exp = score_profile_against_job(job, prof)
        db.add(
            JobProfileMatch(
                job_id=job.id,
                career_profile_id=prof.id,
                score=p_score,
                role_relevance_score=r_score,
                keyword_matches=kw_hits,
                explanation=p_exp,
            )
        )
        if p_score > best_profile_score:
            best_profile_score = p_score
            best_profile = prof
            best_role_score = r_score

    # 2. Evaluate ALL resume versions
    db.query(JobResumeMatch).filter(JobResumeMatch.job_id == job.id).delete()
    job_text = f"{job.title} {job.description} {job.category or ''}".lower()
    resume_match_rows: list[tuple[float, JobResumeMatch]] = []

    for ver in resume_versions:
        ver_skill_names = [
            lnk.skill.normalized_name for lnk in ver.skill_links if lnk.skill and not lnk.skill.is_deleted
        ]
        ver_skill_set = set(ver_skill_names) | (master_skill_set if not ver_skill_names else set())

        matched, transferable, missing = [], [], []
        for req in unique_req_skills:
            rl = req.lower()
            if rl in ver_skill_set:
                matched.append(req)
            elif TRANSFER_MAP.get(rl, set()) & ver_skill_set:
                transferable.append(req)
            else:
                missing.append(req)

        if unique_req_skills:
            skill_ratio = (len(matched) + 0.4 * len(transferable)) / len(unique_req_skills)
            skill_score = round(min(30.0, skill_ratio * 30.0), 2)
        else:
            skill_score = 18.0 if ver_skill_set else 12.0

        # Project relevance /20
        proj_hits = 0
        ver_projects = [lnk.project for lnk in ver.project_links if lnk.project and not lnk.project.is_deleted]
        for proj in ver_projects:
            tokens = [t.lower() for t in (proj.tech_stack or []) + (proj.domains or [])]
            if any(tok in job_text for tok in tokens):
                proj_hits += 1
        project_score = round(min(20.0, (proj_hits / max(1, min(3, len(ver_projects)))) * 20.0), 2) if ver_projects else 6.0

        total = round(
            min(100.0, skill_score + project_score + exp_score + edu_score + best_role_score + loc_score + additional_score),
            2,
        )
        cls = classify_score(total)
        explanation = (
            f"Resume '{ver.resume.name}' ({ver.label}): {total}/100 ({cls.value}). "
            f"Matched {len(matched)} skills, {len(transferable)} transferable, {len(missing)} missing. "
            f"Projects aligned: {proj_hits}/{len(ver_projects)}."
        )
        row = JobResumeMatch(
            job_id=job.id,
            resume_version_id=ver.id,
            total_score=total,
            skill_score=skill_score,
            project_score=project_score,
            experience_score=exp_score,
            education_score=edu_score,
            role_score=best_role_score,
            location_score=loc_score,
            additional_score=additional_score,
            classification=cls,
            matched_skills=matched,
            transferable_skills=transferable,
            missing_skills=missing,
            explanation=explanation,
            is_selected=False,
            rank=1,
        )
        resume_match_rows.append((total, row))

    resume_match_rows.sort(key=lambda x: x[0], reverse=True)
    best_resume_row: JobResumeMatch | None = None
    for idx, (_, row) in enumerate(resume_match_rows, start=1):
        row.rank = idx
        if idx == 1:
            row.is_selected = True
            best_resume_row = row
        db.add(row)

    if best_resume_row:
        overall = best_resume_row.total_score
        matched_out = best_resume_row.matched_skills
        transfer_out = best_resume_row.transferable_skills
        missing_out = best_resume_row.missing_skills
        summary_exp = best_resume_row.explanation
    else:
        # Fallback baseline evaluation against Master Profile when no resume has been uploaded yet
        matched_out, transfer_out, missing_out = [], [], []
        for req in unique_req_skills:
            rl = req.lower()
            if rl in master_skill_set:
                matched_out.append(req)
            elif TRANSFER_MAP.get(rl, set()) & master_skill_set:
                transfer_out.append(req)
            else:
                missing_out.append(req)
        skill_sc = round(((len(matched_out) + 0.4 * len(transfer_out)) / max(1, len(unique_req_skills))) * 30.0, 2) if unique_req_skills else 15.0
        overall = round(min(100.0, skill_sc + 6.0 + exp_score + edu_score + best_role_score + loc_score + additional_score), 2)
        summary_exp = f"Evaluated against Master Profile (no resumes uploaded yet): {overall}/100."

    classification = classify_score(overall)
    in_review = (eligibility_status == EligibilityStatus.BORDERLINE) or (classification == MatchClassification.POTENTIAL)

    existing_match = db.query(JobMatch).filter(JobMatch.job_id == job.id).first()
    if existing_match:
        existing_match.overall_score = overall
        existing_match.classification = classification
        existing_match.eligibility_status = eligibility_status
        existing_match.is_fresher_eligible = is_fresher
        existing_match.is_2027_grad_eligible = is_2027
        existing_match.best_career_profile_id = best_profile.id if best_profile else None
        existing_match.best_resume_version_id = best_resume_row.resume_version_id if best_resume_row else None
        existing_match.matched_skills = matched_out
        existing_match.transferable_skills = transfer_out
        existing_match.missing_skills = missing_out
        existing_match.eligibility_notes = elig_notes
        existing_match.explanation = summary_exp
        existing_match.in_review_queue = in_review
        match_obj = existing_match
    else:
        match_obj = JobMatch(
            job_id=job.id,
            overall_score=overall,
            classification=classification,
            eligibility_status=eligibility_status,
            is_fresher_eligible=is_fresher,
            is_2027_grad_eligible=is_2027,
            best_career_profile_id=best_profile.id if best_profile else None,
            best_resume_version_id=best_resume_row.resume_version_id if best_resume_row else None,
            matched_skills=matched_out,
            transferable_skills=transfer_out,
            missing_skills=missing_out,
            eligibility_notes=elig_notes,
            explanation=summary_exp,
            in_review_queue=in_review,
        )
        db.add(match_obj)

    db.commit()
    db.refresh(match_obj)
    return match_obj


def match_all_active_jobs(db: Session, user: User) -> dict[str, Any]:
    jobs = db.query(Job).filter(Job.status == JobStatus.ACTIVE).all()
    counts = {"total": len(jobs), "excellent": 0, "strong": 0, "potential": 0, "low_priority": 0, "eligible": 0}
    for j in jobs:
        m = match_job_for_user(db, j, user)
        if m.classification == MatchClassification.EXCELLENT:
            counts["excellent"] += 1
        elif m.classification == MatchClassification.STRONG:
            counts["strong"] += 1
        elif m.classification == MatchClassification.POTENTIAL:
            counts["potential"] += 1
        else:
            counts["low_priority"] += 1
        if m.eligibility_status == EligibilityStatus.ELIGIBLE:
            counts["eligible"] += 1
    return counts
