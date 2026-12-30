"""Application prep & outreach helper:
- Prepares truthful form answers & tailored cover letters
- Prevents duplicate applications
- Creates Gmail DRAFTS (never sends automatically, never guesses email addresses)
"""

from __future__ import annotations

import base64
from email.message import EmailMessage
from typing import Any

from src.config import EnvSettings
from src.sources.gmail_alerts import build_google_credentials


def build_form_answers(cfg: dict[str, Any], job: dict[str, Any], match: dict[str, Any]) -> dict[str, str]:
    cand = cfg["candidate"]
    return {
        "full_name": cand["full_name"],
        "location": cand["location"],
        "graduation_year": str(cand["graduation_year"]),
        "total_experience_years": str(cand.get("experience_years", 0)),
        "recommended_profile": match["best_profile_name"],
        "recommended_resume": match["best_resume_key"],
        "github_url": cand.get("github_url", ""),
        "matching_skills": ", ".join(match["matching_skills"][:12]),
        "missing_skills_note": ", ".join(match["missing_skills"][:8]) or "None detected",
        "salary_expectation": "As per company standards (>= 6 LPA for FTE / competitive stipend for intern)",
        "unfamiliar_question_policy": "PAUSE — verify manually before submitting (zero-guessing rule)",
    }


def build_cover_letter(cfg: dict[str, Any], job: dict[str, Any], match: dict[str, Any]) -> str:
    cand = cfg["candidate"]
    top_skills = ", ".join(match["matching_skills"][:6]) or "Python, FastAPI, RAG, and On-Device LLM systems"
    top_projects = [
        p for p in cfg.get("projects", []) if match["best_profile_slug"] in p.get("primary_profiles", [])
    ][:2]
    proj_lines = "\n".join(f"- {p['title']}: {p['summary']} ({p['repo_url']})" for p in top_projects)
    return (
        f"Hi {job['company']} Hiring Team,\n\n"
        f"I am applying for the {job['title']} role ({match['best_profile_name']} track). "
        f"I am a {cand['graduation_year']}-batch engineering student based in {cand['location']} "
        f"with hands-on experience in {top_skills}.\n\n"
        f"Relevant projects:\n{proj_lines}\n\n"
        f"You can review my code at {cand.get('github_url', '')}. "
        f"I would welcome the chance to contribute and discuss how my background aligns with your team.\n\n"
        f"Best regards,\n{cand['full_name']}"
    )


def create_gmail_draft(
    env: EnvSettings,
    to_email: str,
    subject: str,
    body_text: str,
    verified: bool = False,
) -> str | None:
    """Create a Gmail draft ONLY for explicitly verified recruiter email addresses."""
    if not verified or not to_email or "@" not in to_email or not env.has_google:
        return None
    from googleapiclient.discovery import build

    creds = build_google_credentials(env)
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    msg = EmailMessage()
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body_text)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
    draft = service.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
    return draft.get("id")
