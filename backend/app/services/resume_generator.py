"""Truthful resume generation & PDF / DOCX / LaTeX export service."""
import re
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session
import docx
from docx.shared import Pt, Inches
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
from reportlab.lib import colors

from app.config import get_settings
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
from app.services.llm import llm_service


def _escape_tex(text: str) -> str:
    replacements = {
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    out = str(text or "")
    for k, v in replacements.items():
        out = out.replace(k, v)
    return out


def build_resume_snapshot(
    db: Session,
    user: User,
    version: ResumeVersion,
    skills: list[MasterSkill],
    projects: list[MasterProject],
) -> dict[str, Any]:
    educations = (
        db.query(MasterEducation)
        .filter(MasterEducation.user_id == user.id, MasterEducation.is_deleted.is_(False))
        .all()
    )
    experiences = (
        db.query(MasterExperience)
        .filter(MasterExperience.user_id == user.id, MasterExperience.is_deleted.is_(False))
        .all()
    )
    achievements = (
        db.query(MasterAchievement)
        .filter(MasterAchievement.user_id == user.id, MasterAchievement.is_deleted.is_(False))
        .all()
    )
    certifications = (
        db.query(MasterCertification)
        .filter(MasterCertification.user_id == user.id, MasterCertification.is_deleted.is_(False))
        .all()
    )

    skills_by_cat: dict[str, list[str]] = {}
    for sk in skills:
        skills_by_cat.setdefault(sk.category, []).append(sk.name)

    return {
        "header": {
            "full_name": user.full_name,
            "email": user.email or "",
            "phone": user.phone or "",
            "location": user.primary_location,
            "linkedin_url": user.linkedin_url or "",
            "github_url": user.github_url or "",
            "portfolio_url": user.portfolio_url or "",
        },
        "summary": version.summary or "",
        "education": [
            {
                "institution": e.institution,
                "degree": e.degree,
                "field_of_study": e.field_of_study or "",
                "start_year": e.start_year,
                "end_year": e.end_year,
                "gpa": e.gpa or "",
                "coursework": e.coursework or [],
            }
            for e in educations
        ],
        "skills_by_category": skills_by_cat,
        "skills_flat": [s.name for s in skills],
        "projects": [
            {
                "id": p.id,
                "title": p.title,
                "tagline": p.tagline or "",
                "description": p.description,
                "bullets": p.bullets or [],
                "tech_stack": p.tech_stack or [],
                "verified_metrics": p.verified_metrics or [],
                "repo_url": p.repo_url or "",
            }
            for p in projects
        ],
        "experience": [
            {
                "organization": ex.organization,
                "role_title": ex.role_title,
                "experience_type": ex.experience_type,
                "location": ex.location or "",
                "start_date": ex.start_date or "",
                "end_date": ex.end_date or "",
                "bullets": ex.bullets or [],
                "verified_metrics": ex.verified_metrics or [],
            }
            for ex in experiences
        ],
        "achievements": [
            {"title": a.title, "category": a.category, "description": a.description or "", "date_label": a.date_label or ""}
            for a in achievements
        ],
        "certifications": [
            {"name": c.name, "issuer": c.issuer, "issue_date": c.issue_date or ""}
            for c in certifications
        ],
    }


def export_resume_pdf(snapshot: dict[str, Any], out_path: Path) -> str:
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=letter,
        leftMargin=42,
        rightMargin=42,
        topMargin=36,
        bottomMargin=36,
    )
    styles = getSampleStyleSheet()
    name_style = ParagraphStyle("Name", parent=styles["Heading1"], fontSize=18, spaceAfter=2, textColor=colors.HexColor("#0f172a"))
    contact_style = ParagraphStyle("Contact", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#475569"), spaceAfter=6)
    sec_style = ParagraphStyle("Section", parent=styles["Heading2"], fontSize=11, spaceBefore=8, spaceAfter=3, textColor=colors.HexColor("#1e293b"))
    body_style = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9.5, leading=13, spaceAfter=2, textColor=colors.HexColor("#1f2937"))
    bullet_style = ParagraphStyle("Bullet", parent=body_style, leftIndent=12, bulletIndent=4)

    h = snapshot["header"]
    story = [Paragraph(h["full_name"], name_style)]
    contact_parts = [p for p in [h.get("location"), h.get("email"), h.get("phone"), h.get("linkedin_url"), h.get("github_url")] if p]
    if contact_parts:
        story.append(Paragraph(" | ".join(contact_parts), contact_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#cbd5e1"), spaceAfter=6))

    if snapshot.get("summary"):
        story.append(Paragraph("SUMMARY", sec_style))
        story.append(Paragraph(snapshot["summary"], body_style))

    if snapshot.get("education"):
        story.append(Paragraph("EDUCATION", sec_style))
        for edu in snapshot["education"]:
            years = f"{edu.get('start_year') or ''} - {edu.get('end_year') or ''}".strip(" -")
            line = f"<b>{edu['degree']}</b> — {edu['institution']}" + (f" ({years})" if years else "")
            if edu.get("gpa"):
                line += f" | GPA: {edu['gpa']}"
            story.append(Paragraph(line, body_style))

    if snapshot.get("skills_by_category"):
        story.append(Paragraph("TECHNICAL SKILLS", sec_style))
        for cat, items in snapshot["skills_by_category"].items():
            story.append(Paragraph(f"<b>{cat}:</b> {', '.join(items)}", body_style))

    if snapshot.get("experience"):
        story.append(Paragraph("EXPERIENCE", sec_style))
        for ex in snapshot["experience"]:
            dates = f"{ex.get('start_date', '')} - {ex.get('end_date', '')}".strip(" -")
            story.append(Paragraph(f"<b>{ex['role_title']}</b>, {ex['organization']}" + (f" ({dates})" if dates else ""), body_style))
            for b in ex.get("bullets", []):
                story.append(Paragraph(f"• {b}", bullet_style))

    if snapshot.get("projects"):
        story.append(Paragraph("PROJECTS", sec_style))
        for proj in snapshot["projects"]:
            tech = f" <i>[{', '.join(proj['tech_stack'])}]</i>" if proj.get("tech_stack") else ""
            story.append(Paragraph(f"<b>{proj['title']}</b>{tech}", body_style))
            if proj.get("bullets"):
                for b in proj["bullets"]:
                    story.append(Paragraph(f"• {b}", bullet_style))
            else:
                story.append(Paragraph(proj["description"], bullet_style))
            if proj.get("verified_metrics"):
                story.append(Paragraph(f"• Metrics: {'; '.join(proj['verified_metrics'])}", bullet_style))

    if snapshot.get("achievements"):
        story.append(Paragraph("ACHIEVEMENTS & PUBLICATIONS", sec_style))
        for a in snapshot["achievements"]:
            story.append(Paragraph(f"• <b>{a['title']}</b>" + (f" — {a['description']}" if a.get("description") else ""), bullet_style))

    if snapshot.get("certifications"):
        story.append(Paragraph("CERTIFICATIONS", sec_style))
        for c in snapshot["certifications"]:
            story.append(Paragraph(f"• <b>{c['name']}</b> — {c['issuer']}" + (f" ({c['issue_date']})" if c.get("issue_date") else ""), bullet_style))

    doc.build(story)
    return str(out_path)


def export_resume_docx(snapshot: dict[str, Any], out_path: Path) -> str:
    d = docx.Document()
    for section in d.sections:
        section.left_margin = Inches(0.6)
        section.right_margin = Inches(0.6)
        section.top_margin = Inches(0.5)
        section.bottom_margin = Inches(0.5)

    h = snapshot["header"]
    title = d.add_heading(h["full_name"], level=0)
    for run in title.runs:
        run.font.size = Pt(18)

    contact_parts = [p for p in [h.get("location"), h.get("email"), h.get("phone"), h.get("linkedin_url"), h.get("github_url")] if p]
    if contact_parts:
        cp = d.add_paragraph(" | ".join(contact_parts))
        for r in cp.runs:
            r.font.size = Pt(9)

    if snapshot.get("summary"):
        d.add_heading("Summary", level=2)
        d.add_paragraph(snapshot["summary"])

    if snapshot.get("education"):
        d.add_heading("Education", level=2)
        for edu in snapshot["education"]:
            years = f"{edu.get('start_year') or ''} - {edu.get('end_year') or ''}".strip(" -")
            d.add_paragraph(f"{edu['degree']} — {edu['institution']}" + (f" ({years})" if years else ""))

    if snapshot.get("skills_by_category"):
        d.add_heading("Technical Skills", level=2)
        for cat, items in snapshot["skills_by_category"].items():
            p = d.add_paragraph()
            p.add_run(f"{cat}: ").bold = True
            p.add_run(", ".join(items))

    if snapshot.get("experience"):
        d.add_heading("Experience", level=2)
        for ex in snapshot["experience"]:
            p = d.add_paragraph()
            p.add_run(f"{ex['role_title']}, {ex['organization']}").bold = True
            for b in ex.get("bullets", []):
                d.add_paragraph(b, style="List Bullet")

    if snapshot.get("projects"):
        d.add_heading("Projects", level=2)
        for proj in snapshot["projects"]:
            p = d.add_paragraph()
            p.add_run(proj["title"]).bold = True
            if proj.get("tech_stack"):
                p.add_run(f" [{', '.join(proj['tech_stack'])}]").italic = True
            if proj.get("bullets"):
                for b in proj["bullets"]:
                    d.add_paragraph(b, style="List Bullet")
            else:
                d.add_paragraph(proj["description"])

    if snapshot.get("achievements"):
        d.add_heading("Achievements", level=2)
        for a in snapshot["achievements"]:
            d.add_paragraph(f"{a['title']}: {a.get('description', '')}", style="List Bullet")

    if snapshot.get("certifications"):
        d.add_heading("Certifications", level=2)
        for c in snapshot["certifications"]:
            d.add_paragraph(f"{c['name']} — {c['issuer']}", style="List Bullet")

    d.save(str(out_path))
    return str(out_path)


def export_resume_tex(snapshot: dict[str, Any], out_path: Path) -> str:
    h = snapshot["header"]
    contact_parts = [_escape_tex(p) for p in [h.get("location"), h.get("email"), h.get("phone"), h.get("github_url")] if p]
    lines = [
        r"\documentclass[10pt,letterpaper]{article}",
        r"\usepackage[margin=0.6in]{geometry}",
        r"\usepackage{enumitem}",
        r"\usepackage[hidelinks]{hyperref}",
        r"\begin{document}",
        r"\begin{center}",
        rf"  {{\LARGE \textbf{{{_escape_tex(h['full_name'])}}}}} \\",
        rf"  {' | '.join(contact_parts)}",
        r"\end{center}",
    ]
    if snapshot.get("summary"):
        lines += [r"\section*{Summary}", _escape_tex(snapshot["summary"])]
    if snapshot.get("education"):
        lines.append(r"\section*{Education}")
        for edu in snapshot["education"]:
            lines.append(rf"\textbf{{{_escape_tex(edu['degree'])}}} --- {_escape_tex(edu['institution'])} ({edu.get('start_year') or ''}--{edu.get('end_year') or ''}) \\")
    if snapshot.get("skills_by_category"):
        lines.append(r"\section*{Technical Skills}")
        for cat, items in snapshot["skills_by_category"].items():
            lines.append(rf"\textbf{{{_escape_tex(cat)}:}} {_escape_tex(', '.join(items))} \\")
    if snapshot.get("projects"):
        lines.append(r"\section*{Projects}")
        for proj in snapshot["projects"]:
            tech = _escape_tex(", ".join(proj.get("tech_stack", [])))
            lines.append(rf"\textbf{{{_escape_tex(proj['title'])}}} \textit{{{tech}}}")
            lines.append(r"\begin{itemize}[noitemsep,topsep=2pt]")
            for b in (proj.get("bullets") or [proj["description"]]):
                lines.append(rf"  \item {_escape_tex(b)}")
            lines.append(r"\end{itemize}")
    lines.append(r"\end{document}")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return str(out_path)


def export_version_artifacts(db: Session, user: User, version: ResumeVersion) -> ResumeVersion:
    settings = get_settings()
    skills = [
        lnk.skill
        for lnk in sorted(version.skill_links, key=lambda x: x.display_order)
        if lnk.skill and not lnk.skill.is_deleted
    ]
    projects = [
        lnk.project
        for lnk in sorted(version.project_links, key=lambda x: x.display_order)
        if lnk.project and not lnk.project.is_deleted
    ]
    snapshot = build_resume_snapshot(db, user, version, skills, projects)
    version.content_json = snapshot

    base_name = re.sub(r"[^a-zA-Z0-9_-]", "_", f"{version.resume.name}_v{version.version_number}_{version.id[:8]}")
    out_dir = settings.storage_path / "generated"
    version.pdf_path = export_resume_pdf(snapshot, out_dir / f"{base_name}.pdf")
    version.docx_path = export_resume_docx(snapshot, out_dir / f"{base_name}.docx")
    version.tex_path = export_resume_tex(snapshot, out_dir / f"{base_name}.tex")
    db.commit()
    db.refresh(version)
    return version


def tailor_resume_for_job(
    db: Session,
    user: User,
    job: Job,
    base_version: ResumeVersion | None = None,
) -> tuple[ResumeVersion, ResumeGenerationHistory]:
    """Creates a NEW tailored ResumeVersion strictly from verified Master Profile items."""
    all_skills = (
        db.query(MasterSkill)
        .filter(MasterSkill.user_id == user.id, MasterSkill.is_deleted.is_(False))
        .all()
    )
    all_projects = (
        db.query(MasterProject)
        .filter(MasterProject.user_id == user.id, MasterProject.is_deleted.is_(False))
        .all()
    )

    job_text = f"{job.title} {job.description} {job.category or ''}".lower()

    # Rank skills by relevance to job description (only existing verified/user-entered skills)
    scored_skills = sorted(
        all_skills,
        key=lambda s: (1 if s.normalized_name in job_text else 0, s.name.lower()),
        reverse=True,
    )
    # Rank projects by keyword/domain/tech overlap
    def _proj_rel(p: MasterProject) -> int:
        score = 0
        for tok in (p.tech_stack or []) + (p.domains or []):
            if tok.lower() in job_text:
                score += 3
        for w in re.findall(r"[a-zA-Z0-9+#]{3,}", f"{p.title} {p.description}".lower()):
            if w in job_text:
                score += 1
        return score

    ranked_projects = sorted(all_projects, key=_proj_rel, reverse=True)
    selected_projects = [p for p in ranked_projects if _proj_rel(p) > 0][:4] or ranked_projects[:3]

    # Pick or create target Resume container
    if base_version:
        parent_resume = base_version.resume
    else:
        parent_resume = (
            db.query(Resume)
            .filter(Resume.user_id == user.id, Resume.is_deleted.is_(False))
            .first()
        )
        if not parent_resume:
            parent_resume = Resume(
                user_id=user.id,
                name="Tailored Resumes",
                description="Auto-generated tailored versions from verified Master Career Profile",
                is_original=False,
            )
            db.add(parent_resume)
            db.flush()

    max_ver = max([v.version_number for v in parent_resume.versions] or [0])
    top_skill_names = [s.name for s in scored_skills[:6] if s.normalized_name in job_text]
    fallback_summary = (
        f"Final-year {user.degree} undergraduate at {user.college} (Graduating {user.graduation_year}) "
        f"applying for {job.title} at {job.company}."
        + (f" Hands-on experience with {', '.join(top_skill_names)}." if top_skill_names else "")
    )
    prompt = (
        f"Write a concise 2-sentence truthful ATS resume summary for {user.full_name} "
        f"({user.degree}, {user.college}, {user.graduation_year}, fresher) targeting {job.title} at {job.company}. "
        f"ONLY mention these verified skills: {', '.join(s.name for s in scored_skills[:10])}. "
        f"Do NOT fabricate any experience, metric, or skill."
    )
    summary = llm_service.generate_text(
        prompt=prompt,
        system_instruction="Never fabricate skills, experience, metrics, or certifications.",
        fallback=fallback_summary,
    )

    new_version = ResumeVersion(
        resume_id=parent_resume.id,
        version_number=max_ver + 1,
        label=f"Tailored: {job.company} - {job.title}"[:150],
        summary=summary,
        layout_template=base_version.layout_template if base_version else "ats_clean",
        is_tailored=True,
        is_approved=False,  # Always require human review/approval
        source_job_id=job.id,
        parent_version_id=base_version.id if base_version else None,
        ats_score=min(98.0, 65.0 + len(top_skill_names) * 5.0),
    )
    db.add(new_version)
    db.flush()

    for idx, sk in enumerate(scored_skills):
        db.add(
            ResumeSkill(
                resume_version_id=new_version.id,
                skill_id=sk.id,
                display_order=idx,
                emphasis_level="primary" if sk.normalized_name in job_text else "standard",
            )
        )
    for idx, proj in enumerate(selected_projects):
        db.add(
            ResumeProject(
                resume_version_id=new_version.id,
                project_id=proj.id,
                display_order=idx,
            )
        )

    history = ResumeGenerationHistory(
        resume_version_id=new_version.id,
        source_version_id=base_version.id if base_version else None,
        job_id=job.id,
        llm_provider=llm_service.provider,
        model_name=llm_service.model_name,
        rationale=f"Tailored strictly from verified Master Profile for {job.title} at {job.company}. Matched {len(top_skill_names)} job skills.",
        diff_summary={
            "prioritized_skills": top_skill_names,
            "selected_projects": [p.title for p in selected_projects],
            "base_version_id": base_version.id if base_version else None,
        },
        approved=False,
    )
    db.add(history)
    db.commit()
    db.refresh(new_version)
    export_version_artifacts(db, user, new_version)
    return new_version, history
