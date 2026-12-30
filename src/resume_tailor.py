"""Generates single-column ATS-friendly tailored resumes in LaTeX (.tex), DOCX (.docx), and PDF (.pdf).
STRICT TRUTH POLICY: Uses ONLY verified skills & projects from config/profile.yaml.
Never invents missing skills. Before/after score is explicitly labeled as an INTERNAL estimate.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.shared import Inches, Pt
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer


def _safe_slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40]


def _escape_tex(text: str) -> str:
    repl = {
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
    }
    for k, v in repl.items():
        text = text.replace(k, v)
    return text


def _select_projects(cfg: dict[str, Any], profile_slug: str, matching_skills: list[str]) -> list[dict[str, Any]]:
    ms_lower = {s.lower() for s in matching_skills}
    ranked = []
    for proj in cfg.get("projects", []):
        score = 0
        if profile_slug in proj.get("primary_profiles", []):
            score += 5
        score += sum(1 for t in proj.get("tech_stack", []) if t.lower() in ms_lower)
        ranked.append((score, proj))
    ranked.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in ranked[:4]]


def _order_skills(cfg: dict[str, Any], matching_skills: list[str]) -> list[str]:
    verified = cfg.get("verified_skills", [])
    ms_lower = {s.lower() for s in matching_skills}
    matched_first = [s for s in verified if s.lower() in ms_lower]
    rest = [s for s in verified if s.lower() not in ms_lower]
    return matched_first + rest


def _internal_ats_estimate(base_score: float, matched_count: int, total_jd_terms: int) -> tuple[float, float]:
    """Internal heuristic estimate only — NEVER claimed as an employer ATS score."""
    before = round(min(92.0, max(35.0, base_score * 0.85)), 1)
    keyword_density_bonus = min(14.0, (matched_count / max(1, total_jd_terms)) * 14.0)
    after = round(min(95.0, max(before, before + keyword_density_bonus * 0.65 + 3.0)), 1)
    return before, after


def generate_tailored_resume(
    job: dict[str, Any],
    match: dict[str, Any],
    cfg: dict[str, Any],
    out_dir: Path,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cand = cfg["candidate"]
    profile_slug = match["best_profile_slug"]
    matching = match["matching_skills"]
    missing = match["missing_skills"]
    total_jd = len(matching) + len(match["transferable_skills"]) + len(missing)
    before_est, after_est = _internal_ats_estimate(match["match_score"], len(matching), total_jd)

    selected_projects = _select_projects(cfg, profile_slug, matching)
    ordered_skills = _order_skills(cfg, matching)
    stem = f"{_safe_slug(job['company'])}_{_safe_slug(job['title'])}_{match['best_resume_key']}"
    version_key = f"tailored_{stem}_{job['dedup_hash'][:6]}"

    contact_parts = [cand.get("location", "Hyderabad, India")]
    if cand.get("email"):
        contact_parts.append(cand["email"])
    if cand.get("phone"):
        contact_parts.append(cand["phone"])
    if cand.get("github_url"):
        contact_parts.append(cand["github_url"])
    if cand.get("linkedin_url"):
        contact_parts.append(cand["linkedin_url"])
    contact_line = " | ".join(contact_parts)

    # 1. Single-column LaTeX (.tex)
    tex_lines = [
        r"\documentclass[10pt,letterpaper]{article}",
        r"\usepackage[margin=0.6in]{geometry}",
        r"\usepackage[hidelinks]{hyperref}",
        r"\usepackage{enumitem}",
        r"\pagestyle{empty}",
        r"\begin{document}",
        rf"\centerline{{\Large \textbf{{{_escape_tex(cand['full_name'])}}}}}",
        rf"\centerline{{\small {_escape_tex(contact_line)}}}",
        rf"\centerline{{\small Target Track: {_escape_tex(match['best_profile_name'])} | Base: {_escape_tex(match['best_resume_key'])}}}",
        r"\vspace{6pt}",
        r"\section*{Education}",
    ]
    for ed in cand.get("education", []):
        tex_lines.append(
            rf"\textbf{{{_escape_tex(ed['institution'])}}} --- {_escape_tex(ed['degree'])} \hfill {_escape_tex(str(ed['graduation_year']))} \\"
        )
    tex_lines.extend([
        r"\section*{Technical Skills}",
        _escape_tex(", ".join(ordered_skills)),
        r"\section*{Projects}",
    ])
    for proj in selected_projects:
        tex_lines.append(
            rf"\textbf{{{_escape_tex(proj['title'])}}} ({_escape_tex(', '.join(proj['tech_stack'][:6]))}) \hfill \href{{{proj['repo_url']}}}{{GitHub}}"
        )
        tex_lines.append(r"\begin{itemize}[leftmargin=1.2em,noitemsep,topsep=2pt]")
        for hl in proj.get("highlights", []):
            tex_lines.append(rf"  \item {_escape_tex(hl)}")
        tex_lines.append(r"\end{itemize}")
    verified_ach = [a for a in cand.get("achievements", []) if a.get("verified")]
    if verified_ach:
        tex_lines.append(r"\section*{Achievements}")
        tex_lines.append(r"\begin{itemize}[leftmargin=1.2em,noitemsep,topsep=2pt]")
        for a in verified_ach:
            tex_lines.append(rf"  \item {_escape_tex(a['title'])}")
        tex_lines.append(r"\end{itemize}")
    tex_lines.append(r"\end{document}")

    tex_path = out_dir / f"{stem}.tex"
    tex_path.write_text("\n".join(tex_lines), encoding="utf-8")

    # 2. Single-column DOCX (.docx)
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.55)
        section.bottom_margin = Inches(0.55)
        section.left_margin = Inches(0.6)
        section.right_margin = Inches(0.6)
    p_name = doc.add_paragraph()
    r = p_name.add_run(cand["full_name"])
    r.bold = True
    r.font.size = Pt(16)
    doc.add_paragraph(contact_line).runs[0].font.size = Pt(9)
    doc.add_paragraph(f"Target Track: {match['best_profile_name']} | Role: {job['title']} at {job['company']}").runs[0].font.size = Pt(9)

    doc.add_heading("Education", level=2)
    for ed in cand.get("education", []):
        doc.add_paragraph(f"{ed['institution']} — {ed['degree']} ({ed['graduation_year']})")

    doc.add_heading("Technical Skills (Verified Only)", level=2)
    doc.add_paragraph(", ".join(ordered_skills))

    doc.add_heading("Selected Projects", level=2)
    for proj in selected_projects:
        ph = doc.add_paragraph()
        pr = ph.add_run(f"{proj['title']} — {', '.join(proj['tech_stack'][:6])} ({proj['repo_url']})")
        pr.bold = True
        for hl in proj.get("highlights", []):
            doc.add_paragraph(hl, style="List Bullet")

    if verified_ach:
        doc.add_heading("Achievements", level=2)
        for a in verified_ach:
            doc.add_paragraph(a["title"], style="List Bullet")

    docx_path = out_dir / f"{stem}.docx"
    doc.save(str(docx_path))

    # 3. Single-column PDF (.pdf)
    pdf_path = out_dir / f"{stem}.pdf"
    styles = getSampleStyleSheet()
    name_style = ParagraphStyle("Name", parent=styles["Heading1"], fontSize=16, spaceAfter=4)
    sec_style = ParagraphStyle("Sec", parent=styles["Heading2"], fontSize=11, spaceBefore=10, spaceAfter=3)
    body_style = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9.2, leading=12.5, spaceAfter=3)
    story = [
        Paragraph(cand["full_name"], name_style),
        Paragraph(contact_line, body_style),
        Paragraph(f"Target Track: <b>{match['best_profile_name']}</b> | Base Resume: {match['best_resume_key']}", body_style),
        HRFlowable(width="100%", thickness=0.6),
        Paragraph("Education", sec_style),
    ]
    for ed in cand.get("education", []):
        story.append(Paragraph(f"<b>{ed['institution']}</b> — {ed['degree']} ({ed['graduation_year']})", body_style))
    story.append(Paragraph("Technical Skills (Verified Only)", sec_style))
    story.append(Paragraph(", ".join(ordered_skills), body_style))
    story.append(Paragraph("Projects", sec_style))
    for proj in selected_projects:
        story.append(Paragraph(f"<b>{proj['title']}</b> ({', '.join(proj['tech_stack'][:6])}) — {proj['repo_url']}", body_style))
        for hl in proj.get("highlights", []):
            story.append(Paragraph(f"• {hl}", body_style))
    if verified_ach:
        story.append(Paragraph("Achievements", sec_style))
        for a in verified_ach:
            story.append(Paragraph(f"• {a['title']}", body_style))
    SimpleDocTemplate(str(pdf_path), pagesize=LETTER, topMargin=38, bottomMargin=38, leftMargin=44, rightMargin=44).build(story)

    return {
        "version_key": version_key,
        "career_profile_slug": profile_slug,
        "source_job_hash": job["dedup_hash"],
        "is_original": False,
        "local_tex": str(tex_path),
        "local_docx": str(docx_path),
        "local_pdf": str(pdf_path),
        "before_ats_estimate": before_est,
        "after_ats_estimate": after_est,
        "notes": (
            f"Internal ATS compatibility estimate (not an employer ATS score): "
            f"{before_est}% -> {after_est}%. Verified skills only; missing skills NOT added: "
            f"{', '.join(missing[:8]) if missing else 'None'}."
        ),
    }
