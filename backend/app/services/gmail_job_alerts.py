"""Permitted Gmail Job-Alert Parser for LinkedIn, Naukri, Indeed, Wellfound, and Internshala.

Reads job alert emails already delivered to your Gmail inbox via OAuth2 (NO unauthorized bots
or prohibited scraping of LinkedIn/Naukri/Indeed). Extracts job links/titles and saves only
jobs matching your strict Hyderabad/Telangana or Remote + 5-profile engineering filters.
"""
import re
from typing import Any
from urllib.parse import urlparse
from sqlalchemy.orm import Session

from app.services.filters import is_location_allowed, is_role_allowed
from app.services.gmail_service import gmail_service
from app.services.job_discovery import upsert_job

ALERT_QUERY = "from:(linkedin.com OR naukri.com OR indeed.com OR wellfound.com OR internshala.com OR glassdoor.com) newer_than:14d"

PLATFORM_MAP = {
    "linkedin": "linkedin_alert",
    "naukri": "naukri_alert",
    "indeed": "indeed_alert",
    "wellfound": "wellfound_alert",
    "internshala": "internshala_alert",
    "glassdoor": "glassdoor_alert",
}


def _detect_platform(sender: str) -> str:
    low = (sender or "").lower()
    for k, v in PLATFORM_MAP.items():
        if k in low:
            return v
    return "gmail_alert"


def parse_gmail_job_alerts(db: Session, max_emails: int = 20) -> dict[str, Any]:
    res = gmail_service.list_recent_messages(query=ALERT_QUERY, max_results=max_emails)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error"), "emails_checked": 0, "inserted": 0}

    emails = res.get("messages", [])
    inserted = 0
    skipped = 0
    matched_items = []

    for m in emails:
        subject = (m.get("subject") or "").strip()
        snippet = (m.get("snippet") or "").strip()
        sender = (m.get("from") or "").strip()
        platform = _detect_platform(sender)

        # Clean common alert subject prefixes
        clean_title = re.sub(
            r"^(new jobs?:|job alert:|“|\"|jobs matching|we found|recommended jobs?:)\s*",
            "",
            subject,
            flags=re.IGNORECASE,
        ).strip(" \"“”'")

        role_ok, _ = is_role_allowed(f"{clean_title} {snippet}")
        if not role_ok:
            skipped += 1
            continue

        # Infer location hint from subject/snippet
        comb = f"{subject} {snippet}".lower()
        loc = "Hyderabad, India" if "hyderabad" in comb else ("Remote India" if "remote" in comb else "")
        loc_ok, _ = is_location_allowed(loc)
        if not loc_ok:
            skipped += 1
            continue

        # Build canonical reference URL pointing to the Gmail message if no direct link in snippet
        urls = re.findall(r"https?://[^\s<>\"')]+", snippet)
        job_url = urls[0] if urls else f"https://mail.google.com/mail/u/0/#inbox/{m['id']}"

        # Infer company name heuristically without fabricating
        company = "See job alert email"
        mc = re.search(r"\bat\s+([A-Z][A-Za-z0-9 &.,'-]{1,40})", clean_title)
        if mc:
            company = mc.group(1).strip()

        job, created = upsert_job(
            db,
            {
                "external_job_id": f"gmail-{m['id']}",
                "title": clean_title[:250] or subject[:250],
                "company": company,
                "location": loc,
                "description": f"[From {platform} email]\nSubject: {subject}\n\n{snippet}",
                "application_url": job_url,
                "source_name": platform,
            },
        )
        if created:
            inserted += 1
            matched_items.append({"title": job.title, "company": job.company, "source": platform, "location": loc})

    return {
        "ok": True,
        "emails_checked": len(emails),
        "inserted": inserted,
        "skipped_filtered": skipped,
        "items": matched_items,
    }
