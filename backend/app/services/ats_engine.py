"""#5.1 Advanced ATS Resume Optimization Engine.

Analyzes complete job descriptions (with optional permitted HTML fetch), compares against
a selected resume version + verified Master Career Profile, produces a truthful single-column
ATS-optimized ResumeVersion (PDF/DOCX/LaTeX), and computes a transparent before/after
internal ATS compatibility estimate (never claimed as a vendor ATS score).
"""
import re
from pathlib import Path
from typing import Any
import httpx
from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.profile import (
    MasterAchievement,
    MasterCertification,
    MasterEducation,
    MasterExperience,
    MasterProject,
    MasterSkill,
    User,
)
from app.models.resume import (
    Resume,
    ResumeGenerationHistory,
    ResumeProject,
    ResumeSkill,
    ResumeVersion,
)
from app.services.job_discovery import strip_html
from app.services.llm import llm_service
from app.services.matching import TRANSFER_MAP
from app.services.resume_generator import export_version_artifacts
from app.services.resume_parser import KNOWN_SKILLS

# Domain / soft skill / ATS alias dictionaries (deterministic, truthful)
DOMAIN_KEYWORDS = [
    "edge ai", "on-device ai", "mobile ai", "embedded systems", "computer vision",
    "nlp", "natural language processing", "generative ai", "genai", "agentic ai",
    "rag", "llm", "llm infrastructure", "mlops", "llmops", "distributed systems",
    "microservices", "cloud native", "backend", "full stack", "android", "firmware",
    "model optimization", "quantization", "pruning", "inference", "real-time",
    "autonomous agents", "evaluation", "observability", "data engineering",
]

SOFT_SKILLS = [
    "communication", "collaboration", "teamwork", "problem solving", "problem-solving",
    "ownership", "debugging", "code review", "documentation", "agile", "scrum",
    "mentorship", "system design", "cross-functional", "analytical", "testing",
]

TERM_ALIASES: dict[str, list[str]] = {
    "c++": ["cpp", "modern c++", "c++17", "c++20"],
    "python": ["python3", "py"],
    "pytorch": ["torch"],
    "tensorflow lite": ["tflite", "tf lite"],
    "onnx runtime": ["ort", "onnxruntime"],
    "kubernetes": ["k8s"],
    "javascript": ["js", "es6"],
    "typescript": ["ts"],
    "postgresql": ["postgres", "psql"],
    "rest api": ["restful", "rest apis"],
    "ci/cd": ["cicd", "github actions", "continuous integration"],
    "llm": ["large language model", "large language models"],
    "rag": ["retrieval augmented generation", "retrieval-augmented generation"],
    "on-device ai": ["on-device ml", "on device ai", "edge inference"],
}


def fetch_job_description_from_url(url: str, timeout: float = 12.0) -> tuple[str | None, str | None]:
    """Permitted, non-evasive HTTP fetch of a public job posting URL (never bypasses anti-bot/CAPTCHA)."""
    if not url or not url.startswith(("http://", "https://")):
        return None, "Invalid URL"
    try:
        with httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "CareerPilotAI-ATSAnalyzer/1.0 (+https://localhost)"},
        ) as client:
            resp = client.get(url)
            if resp.status_code in {401, 403, 429}:
                return None, f"Access restricted (HTTP {resp.status_code}); using stored job description."
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "")
            if "html" not in ctype and "text" not in ctype:
                return None, f"Unsupported content type: {ctype}"
            cleaned = strip_html(resp.text)
            if any(marker in cleaned.lower() for marker in ["captcha", "verify you are human", "cloudflare"]):
                return None, "Page gated by bot protection/CAPTCHA; skipped web fetch and used stored JD."
            return cleaned[:15000], None
    except Exception as exc:
        return None, f"Web fetch unavailable ({exc}); using stored job description."


def _match_phrase(phrase: str, text_low: str) -> bool:
    pat = r"(?<![a-zA-Z0-9+#])" + re.escape(phrase.lower()) + r"(?![a-zA-Z0-9+#])"
    return bool(re.search(pat, text_low))


def analyze_job_description(job: Job, fetched_text: str | None = None) -> dict[str, Any]:
    """Classifies the complete JD into mandatory, preferred, responsibilities, keywords, domain, edu, exp."""
    raw_jd = fetched_text if (fetched_text and len(fetched_text) > len(job.description)) else job.description
    jd_text = raw_jd or job.title
    jd_low = jd_text.lower()
    lines = [ln.strip(" •-*·\t") for ln in jd_text.splitlines() if ln.strip()]

    mandatory_section = ""
    preferred_section = ""
    resp_section = ""
    current = "general"

    for ln in lines:
        low = ln.lower()
        if any(h in low for h in ["preferred", "nice to have", "bonus", "plus", "good to have"]):
            current = "preferred"
            continue
        if any(h in low for h in ["responsibilit", "what you'll do", "what you will do", "day to day", "your role"]):
            current = "responsibilities"
            continue
        if any(h in low for h in ["requirement", "must have", "qualification", "mandatory", "who you are", "skills required"]):
            current = "mandatory"
            continue

        if current == "preferred":
            preferred_section += "\n" + ln
        elif current == "responsibilities":
            resp_section += "\n" + ln
        elif current == "mandatory":
            mandatory_section += "\n" + ln

    def _extract_skills(txt: str) -> list[str]:
        low = txt.lower()
        found = []
        for sk in KNOWN_SKILLS:
            if _match_phrase(sk, low):
                found.append(sk)
            else:
                for alias in TERM_ALIASES.get(sk.lower(), []):
                    if _match_phrase(alias, low):
                        found.append(sk)
                        break
        return sorted(set(found))

    all_skills = _extract_skills(jd_text)
    preferred_skills = _extract_skills(preferred_section) if preferred_section else []
    mandatory_skills = _extract_skills(mandatory_section) if mandatory_section else []
    # Any skill not explicitly in preferred defaults to mandatory when mandatory section is sparse
    if not mandatory_skills:
        mandatory_skills = [s for s in all_skills if s not in preferred_skills]
    else:
        preferred_skills = [s for s in preferred_skills if s not in mandatory_skills]

    responsibilities = [
        ln for ln in resp_section.splitlines() if 15 <= len(ln.strip()) <= 260
    ][:10]
    if not responsibilities:
        responsibilities = [
            ln for ln in lines if re.match(r"^(build|design|develop|implement|optimize|deploy|write|collaborate|maintain|research|lead)\b", ln.lower())
        ][:8]

    domain_hits = sorted({d for d in DOMAIN_KEYWORDS if d in jd_low})
    soft_hits = sorted({s for s in SOFT_SKILLS if s in jd_low})

    # ATS terminology / alias variations found
    alias_notes = {}
    for sk in all_skills:
        alts = [a for a in TERM_ALIASES.get(sk.lower(), []) if _match_phrase(a, jd_low)]
        if alts:
            alias_notes[sk] = alts

    edu_reqs = []
    for pat_label in ["B.Tech", "B.E.", "Bachelor", "Master", "M.Tech", "PhD", "Computer Science", "Information Technology", "Electronics", "Electrical"]:
        if pat_label.lower() in jd_low:
            edu_reqs.append(pat_label)

    return {
        "job_title": job.title,
        "company": job.company,
        "mandatory_skills": mandatory_skills,
        "preferred_skills": preferred_skills,
        "technical_keywords": all_skills,
        "responsibilities": responsibilities,
        "domain_knowledge": domain_hits,
        "soft_skills": soft_hits,
        "education_requirements": edu_reqs or ([job.education_requirements] if job.education_requirements else []),
        "experience_requirements": job.experience_raw or "Not specified",
        "ats_terminology_aliases": alias_notes,
        "jd_char_count": len(jd_text),
        "used_web_fetch": bool(fetched_text and len(fetched_text) > len(job.description)),
    }


def compare_resume_to_jd(
    jd_analysis: dict[str, Any],
    user: User,
    resume_skills: list[MasterSkill],
    resume_projects: list[MasterProject],
    experiences: list[MasterExperience],
    educations: list[MasterEducation],
    job: Job,
) -> dict[str, Any]:
    """Compares resume + verified profile against JD without ever claiming JD keywords as owned skills."""
    skill_norm_map = {s.normalized_name: s.name for s in resume_skills}
    owned_norm = set(skill_norm_map.keys())
    mandatory = jd_analysis["mandatory_skills"]
    preferred = jd_analysis["preferred_skills"]
    all_req = jd_analysis["technical_keywords"]

    matched_keywords: list[str] = []
    partially_matched: list[str] = []
    missing_keywords: list[str] = []
    truthful_highlights: list[str] = []

    for kw in all_req:
        kl = kw.lower()
        if kl in owned_norm:
            matched_keywords.append(kw)
            truthful_highlights.append(skill_norm_map[kl])
        elif TRANSFER_MAP.get(kl, set()) & owned_norm:
            partially_matched.append(kw)
        else:
            missing_keywords.append(kw)

    mandatory_missing = [k for k in mandatory if k in missing_keywords]
    preferred_missing = [k for k in preferred if k in missing_keywords]

    relevant_projects = []
    for p in resume_projects:
        proj_text = f"{p.title} {p.description} {' '.join(p.tech_stack or [])} {' '.join(p.domains or [])}".lower()
        hits = [k for k in all_req + jd_analysis["domain_knowledge"] if _match_phrase(k, proj_text)]
        if hits:
            relevant_projects.append({
                "id": p.id,
                "title": p.title,
                "matched_terms": sorted(set(hits)),
                "relevance_count": len(set(hits)),
            })
    relevant_projects.sort(key=lambda x: x["relevance_count"], reverse=True)

    experience_gaps = []
    if job.experience_min_years and job.experience_min_years >= 2:
        experience_gaps.append(
            f"JD asks for ~{job.experience_min_years}+ years experience; user is {user.experience_level} (grad {user.graduation_year})."
        )
    if not experiences:
        experience_gaps.append("No formal internships/work experience records entered in Master Profile yet.")

    edu_eligible = True
    edu_note = f"{user.degree}, {user.college} (Graduating {user.graduation_year})."
    req_edu_low = " ".join(jd_analysis["education_requirements"]).lower()
    if "phd" in req_edu_low and "required" in (job.description or "").lower():
        edu_eligible = False
        edu_note += " JD may require a PhD."

    return {
        "matched_keywords": matched_keywords,
        "partially_matched_skills": partially_matched,
        "missing_keywords": missing_keywords,
        "mandatory_missing": mandatory_missing,
        "preferred_missing": preferred_missing,
        "relevant_projects": relevant_projects,
        "missing_qualifications": mandatory_missing + experience_gaps,
        "experience_gaps": experience_gaps,
        "education_eligibility": {"eligible": edu_eligible, "note": edu_note},
        "truthfully_highlightable_skills": sorted(set(truthful_highlights)),
    }


def compute_ats_compatibility(
    jd_analysis: dict[str, Any],
    comparison: dict[str, Any],
    version: ResumeVersion | None,
    has_single_column_export: bool,
    summary_text: str,
    project_count: int,
) -> dict[str, Any]:
    """Transparent internal ATS compatibility estimate (100 pts). NOT an employer vendor score."""
    mandatory = jd_analysis["mandatory_skills"]
    all_kw = jd_analysis["technical_keywords"]
    resps = jd_analysis["responsibilities"]

    # 1. Mandatory skill coverage (30)
    if mandatory:
        man_matched = len([k for k in mandatory if k in comparison["matched_keywords"]])
        man_partial = len([k for k in mandatory if k in comparison["partially_matched_skills"]])
        mandatory_score = round(min(30.0, ((man_matched + 0.35 * man_partial) / len(mandatory)) * 30.0), 2)
    else:
        mandatory_score = 22.0 if comparison["matched_keywords"] else 15.0

    # 2. Technical keyword alignment (20)
    if all_kw:
        kw_matched = len(comparison["matched_keywords"])
        kw_partial = len(comparison["partially_matched_skills"])
        keyword_score = round(min(20.0, ((kw_matched + 0.35 * kw_partial) / len(all_kw)) * 20.0), 2)
    else:
        keyword_score = 14.0

    # 3. Relevant project alignment (20)
    rel_projs = len(comparison["relevant_projects"])
    project_score = round(min(20.0, (rel_projs / max(1, min(3, max(1, project_count)))) * 20.0), 2) if rel_projs else 4.0

    # 4. Responsibilities alignment (10)
    resp_text = f"{summary_text} " + " ".join(p["title"] + " " + " ".join(p["matched_terms"]) for p in comparison["relevant_projects"])
    resp_low = resp_text.lower()
    if resps:
        resp_hits = sum(
            1 for r in resps if any(w in resp_low for w in re.findall(r"[a-zA-Z]{5,}", r.lower())[:5])
        )
        resp_score = round(min(10.0, (resp_hits / len(resps)) * 10.0), 2)
    else:
        resp_score = 6.0

    # 5. Education and experience eligibility (10)
    edu_exp = 10.0 if (comparison["education_eligibility"]["eligible"] and not comparison["experience_gaps"]) else (
        7.0 if comparison["education_eligibility"]["eligible"] else 3.0
    )

    # 6. ATS formatting and readability (10)
    formatting_issues = []
    fmt_score = 10.0
    if not has_single_column_export:
        fmt_score -= 3.0
        formatting_issues.append("Not yet exported in single-column ATS-readable PDF/DOCX/LaTeX template.")
    if not summary_text or len(summary_text.strip()) < 30:
        fmt_score -= 2.0
        formatting_issues.append("Professional summary is missing or too brief.")
    if project_count == 0:
        fmt_score -= 2.0
        formatting_issues.append("No structured projects linked to this resume version.")
    if version and version.layout_template not in {"ats_clean", "ats_single_column"}:
        fmt_score -= 1.0
        formatting_issues.append(f"Layout '{version.layout_template}' is not marked single-column ATS optimized.")
    fmt_score = max(0.0, round(fmt_score, 2))

    total = round(min(100.0, mandatory_score + keyword_score + project_score + resp_score + edu_exp + fmt_score), 2)
    return {
        "disclaimer": "Internal ATS compatibility estimate only — not an employer ATS vendor score or guaranteed screening result.",
        "total_score": total,
        "breakdown": {
            "mandatory_skill_coverage": {"score": mandatory_score, "max": 30},
            "technical_keyword_alignment": {"score": keyword_score, "max": 20},
            "relevant_project_alignment": {"score": project_score, "max": 20},
            "responsibilities_alignment": {"score": resp_score, "max": 10},
            "education_experience_eligibility": {"score": edu_exp, "max": 10},
            "ats_formatting_readability": {"score": fmt_score, "max": 10},
        },
        "formatting_issues": formatting_issues,
    }


def optimize_resume_for_job(
    db: Session,
    user: User,
    job: Job,
    base_version: ResumeVersion | None = None,
    fetch_web: bool = False,
) -> dict[str, Any]:
    """Runs the full #5.1 pipeline: JD analysis -> before eval -> truthful modification -> PDF/DOCX/TeX -> after eval."""
    fetched_text, fetch_note = (None, None)
    if fetch_web and job.application_url:
        fetched_text, fetch_note = fetch_job_description_from_url(job.application_url)

    jd_analysis = analyze_job_description(job, fetched_text=fetched_text)
    if fetch_note:
        jd_analysis["web_fetch_note"] = fetch_note

    all_skills = db.query(MasterSkill).filter(MasterSkill.user_id == user.id, MasterSkill.is_deleted.is_(False)).all()
    all_projects = db.query(MasterProject).filter(MasterProject.user_id == user.id, MasterProject.is_deleted.is_(False)).all()
    experiences = db.query(MasterExperience).filter(MasterExperience.user_id == user.id, MasterExperience.is_deleted.is_(False)).all()
    educations = db.query(MasterEducation).filter(MasterEducation.user_id == user.id, MasterEducation.is_deleted.is_(False)).all()

    # Determine base resume skills/projects for "before" evaluation
    if base_version:
        orig_skills = [lnk.skill for lnk in sorted(base_version.skill_links, key=lambda x: x.display_order) if lnk.skill and not lnk.skill.is_deleted]
        orig_projects = [lnk.project for lnk in sorted(base_version.project_links, key=lambda x: x.display_order) if lnk.project and not lnk.project.is_deleted]
        orig_summary = base_version.summary or ""
        orig_has_export = bool(base_version.pdf_path and Path(base_version.pdf_path).exists())
    else:
        orig_skills = list(all_skills)
        orig_projects = list(all_projects)
        orig_summary = ""
        orig_has_export = False

    before_cmp = compare_resume_to_jd(jd_analysis, user, orig_skills, orig_projects, experiences, educations, job)
    before_ats = compute_ats_compatibility(
        jd_analysis, before_cmp, base_version, orig_has_export, orig_summary, len(orig_projects)
    )

    # Modify strictly using verified Master Profile records (NEVER fabricate missing skills!)
    req_norm = {k.lower() for k in jd_analysis["technical_keywords"]}
    man_norm = {k.lower() for k in jd_analysis["mandatory_skills"]}

    def _skill_rank(s: MasterSkill):
        return (
            2 if s.normalized_name in man_norm else (1 if s.normalized_name in req_norm else 0),
            1 if s.verification_status.value == "VERIFIED" else 0,
            s.name.lower(),
        )

    ordered_skills = sorted(all_skills, key=_skill_rank, reverse=True)
    matched_master_skills = [s.name for s in ordered_skills if s.normalized_name in req_norm]

    # Select & order most relevant projects
    proj_scores: list[tuple[int, MasterProject]] = []
    for p in all_projects:
        pt = f"{p.title} {p.description} {' '.join(p.tech_stack or [])} {' '.join(p.domains or [])}".lower()
        hits = sum(2 for k in jd_analysis["mandatory_skills"] if _match_phrase(k, pt))
        hits += sum(1 for k in jd_analysis["preferred_skills"] + jd_analysis["domain_knowledge"] if _match_phrase(k, pt))
        proj_scores.append((hits, p))
    proj_scores.sort(key=lambda x: x[0], reverse=True)
    selected_projects = [p for h, p in proj_scores if h > 0][:5] or [p for _, p in proj_scores[:4]]

    # Craft truthful, natural summary (no keyword stuffing)
    highlight_str = ", ".join(matched_master_skills[:6])
    fallback_summary = (
        f"Final-year {user.degree} undergraduate at {user.college} (Class of {user.graduation_year}), "
        f"targeting the {job.title} role at {job.company}."
        + (f" Verified experience includes {highlight_str}." if highlight_str else "")
    )
    summary = llm_service.generate_text(
        prompt=(
            f"Rewrite a truthful, ATS-friendly 2-3 sentence summary for {user.full_name} "
            f"({user.degree}, {user.college}, {user.graduation_year}) applying to {job.title} at {job.company}. "
            f"ONLY use these verified skills: {', '.join(matched_master_skills[:8]) or ', '.join(s.name for s in ordered_skills[:6])}. "
            f"Do NOT invent any missing skill, metric, or experience. Do NOT keyword-stuff."
        ),
        system_instruction="Never fabricate skills, experience, certifications, publications, or metrics.",
        fallback=fallback_summary,
    )

    # Target resume container (preserve original untouched!)
    if base_version:
        parent_resume = base_version.resume
    else:
        parent_resume = db.query(Resume).filter(Resume.user_id == user.id, Resume.is_deleted.is_(False)).first()
        if not parent_resume:
            parent_resume = Resume(
                user_id=user.id,
                name="ATS Optimized Resumes",
                description="Single-column ATS-optimized versions generated from verified Master Career Profile",
                is_original=False,
            )
            db.add(parent_resume)
            db.flush()

    max_ver = max([v.version_number for v in parent_resume.versions] or [0])
    new_ver = ResumeVersion(
        resume_id=parent_resume.id,
        version_number=max_ver + 1,
        label=f"ATS: {job.company} - {job.title}"[:150],
        summary=summary,
        layout_template="ats_single_column",
        is_tailored=True,
        is_approved=False,
        source_job_id=job.id,
        parent_version_id=base_version.id if base_version else None,
    )
    db.add(new_ver)
    db.flush()

    for idx, sk in enumerate(ordered_skills):
        db.add(
            ResumeSkill(
                resume_version_id=new_ver.id,
                skill_id=sk.id,
                display_order=idx,
                emphasis_level="primary" if sk.normalized_name in req_norm else "standard",
            )
        )
    for idx, proj in enumerate(selected_projects):
        db.add(
            ResumeProject(
                resume_version_id=new_ver.id,
                project_id=proj.id,
                display_order=idx,
            )
        )

    db.commit()
    db.refresh(new_ver)
    new_ver = export_version_artifacts(db, user, new_ver)

    after_cmp = compare_resume_to_jd(jd_analysis, user, ordered_skills, selected_projects, experiences, educations, job)
    after_ats = compute_ats_compatibility(
        jd_analysis, after_cmp, new_ver, True, summary, len(selected_projects)
    )
    new_ver.ats_score = after_ats["total_score"]

    newly_matched = sorted(set(after_cmp["matched_keywords"]) - set(before_cmp["matched_keywords"]))
    modifications = [
        "Created new separate version using single-column ATS-readable layout (original preserved untouched).",
        f"Reordered {len(ordered_skills)} verified skills to prioritize {len(matched_master_skills)} JD-relevant skills.",
        f"Selected and ordered {len(selected_projects)} most relevant verified project(s).",
        "Rewrote professional summary truthfully for the target role without fabricating missing skills.",
        "Exported PDF, DOCX, and LaTeX source files.",
    ]
    if after_cmp["missing_keywords"]:
        modifications.append(
            f"Left {len(after_cmp['missing_keywords'])} unsupported JD keyword(s) OUT of the resume to preserve truthfulness."
        )

    history = ResumeGenerationHistory(
        resume_version_id=new_ver.id,
        source_version_id=base_version.id if base_version else None,
        job_id=job.id,
        llm_provider=llm_service.provider,
        model_name=llm_service.model_name,
        rationale="Advanced ATS Optimization (#5.1)",
        diff_summary={
            "before_score": before_ats["total_score"],
            "after_score": after_ats["total_score"],
            "newly_matched_keywords": newly_matched,
            "missing_keywords": after_cmp["missing_keywords"],
            "modifications": modifications,
            "jd_analysis": jd_analysis,
        },
        approved=False,
    )
    db.add(history)
    db.commit()
    db.refresh(new_ver)

    return {
        "original_resume_version_id": base_version.id if base_version else None,
        "tailored_resume_version_id": new_ver.id,
        "tailored_label": new_ver.label,
        "layout_template": new_ver.layout_template,
        "is_approved": new_ver.is_approved,
        "exports": {
            "pdf": f"/api/v1/resumes/versions/{new_ver.id}/download/pdf",
            "docx": f"/api/v1/resumes/versions/{new_ver.id}/download/docx",
            "tex": f"/api/v1/resumes/versions/{new_ver.id}/download/tex",
        },
        "jd_analysis": jd_analysis,
        "comparison_before": before_cmp,
        "comparison_after": after_cmp,
        "compatibility_report": {
            "disclaimer": after_ats["disclaimer"],
            "original_estimate": before_ats,
            "modified_estimate": after_ats,
            "score_delta": round(after_ats["total_score"] - before_ats["total_score"], 2),
            "newly_matched_keywords": newly_matched,
            "remaining_missing_keywords": after_cmp["missing_keywords"],
            "formatting_issues_resolved": [
                iss for iss in before_ats["formatting_issues"] if iss not in after_ats["formatting_issues"]
            ],
            "remaining_formatting_issues": after_ats["formatting_issues"],
            "unsupported_requirements": after_cmp["mandatory_missing"],
        },
        "missing_skills_report": {
            "mandatory_missing": after_cmp["mandatory_missing"],
            "preferred_missing": after_cmp["preferred_missing"],
            "partially_matched_transferable": after_cmp["partially_matched_skills"],
        },
        "modifications_explanation": modifications,
        "history_id": history.id,
    }
