"""Parse job alerts delivered to Gmail strictly from the 8 allowed platforms:
Naukri, Indeed, Internshala, LinkedIn, Wellfound, Glassdoor, Angel.co, Idealist.
No unauthorized scraping — reads only the user's own Gmail alert emails via OAuth.
"""

from __future__ import annotations

import base64
import re
from typing import Any

from src.config import EnvSettings
from src.sources.public_apis import make_dedup_hash, strip_html

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/spreadsheets",
]

ALERT_URL_PATTERNS = {
    "Naukri": re.compile(r"https://(?:www\.)?naukri\.com/job-listings-[^\s\"'<>]+", re.I),
    "Indeed": re.compile(r"https://(?:in\.|www\.)?indeed\.com/(?:viewjob|rc/clk)\?[^\s\"'<>]+", re.I),
    "Internshala": re.compile(r"https://(?:www\.)?internshala\.com/internship/detail/[^\s\"'<>]+", re.I),
    "LinkedIn": re.compile(r"https://(?:www\.)?linkedin\.com/(?:comm/)?jobs/view/\d+[^\s\"'<>]*", re.I),
    "Wellfound": re.compile(r"https://(?:www\.)?wellfound\.com/jobs/[^\s\"'<>]+", re.I),
    "Glassdoor": re.compile(r"https://(?:www\.)?glassdoor\.(?:co\.in|com)/(?:job-listing|partner/jobListing)[^\s\"'<>]*", re.I),
    "Angel.co": re.compile(r"https://(?:www\.)?angel\.co/company/[^\s\"'<>]+/jobs[^\s\"'<>]*", re.I),
    "Idealist": re.compile(r"https://(?:www\.)?idealist\.org/en/(?:nonprofit-job|internship)/[^\s\"'<>]+", re.I),
}


def build_google_credentials(env: EnvSettings):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials(
        token=None,
        refresh_token=env.refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=env.google_client_id,
        client_secret=env.google_client_secret,
        scopes=GMAIL_SCOPES,
    )
    creds.refresh(Request())
    return creds


def _extract_body(payload: dict[str, Any]) -> str:
    if payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="ignore")
    parts = payload.get("parts") or []
    chunks: list[str] = []
    for part in parts:
        mime = part.get("mimeType", "")
        if mime in ("text/html", "text/plain") and part.get("body", {}).get("data"):
            chunks.append(base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="ignore"))
        elif part.get("parts"):
            chunks.append(_extract_body(part))
    return "\n".join(chunks)


def fetch_gmail_alert_jobs(env: EnvSettings, max_messages: int = 50) -> list[dict[str, Any]]:
    if not env.has_google:
        return []
    from googleapiclient.discovery import build

    creds = build_google_credentials(env)
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    query = (
        "(from:naukri.com OR from:indeed.com OR from:internshala.com OR from:linkedin.com "
        "OR from:wellfound.com OR from:glassdoor.com OR from:glassdoor.co.in "
        "OR from:angel.co OR from:idealist.org) "
        "(job OR intern OR internship OR alert OR hiring OR developer OR engineer) newer_than:14d"
    )
    res = service.users().messages().list(userId="me", q=query, maxResults=max_messages).execute()
    messages = res.get("messages", [])
    discovered: dict[str, dict[str, Any]] = {}

    for msg_meta in messages:
        msg = service.users().messages().get(userId="me", id=msg_meta["id"], format="full").execute()
        headers = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}
        subject = headers.get("subject", "")
        if any(k in subject.lower() for k in ("successfully submitted", "thank you for applying", "application received", "application update")):
            continue
        sender = headers.get("from", "").lower()
        body = _extract_body(msg.get("payload", {}))
        plain = strip_html(body)[:5000]

        for source, pat in ALERT_URL_PATTERNS.items():
            key = source.lower()
            if key not in sender and key not in body.lower():
                continue
            for match in pat.findall(body):
                clean_url = match.split("&amp;")[0]
                if "/applications/" in clean_url.lower():
                    continue
                title_hint = subject.strip() or f"{source} Job Alert"
                company_hint = "See Listing"
                dedup = make_dedup_hash(company_hint, title_hint, clean_url)
                discovered.setdefault(
                    dedup,
                    {
                        "dedup_hash": dedup,
                        "source": f"Gmail Alert ({source})",
                        "title": title_hint[:140],
                        "company": company_hint,
                        "location": "Hyderabad / Remote (verify in alert)",
                        "work_mode": "Remote" if "remote" in plain.lower() else "Hyderabad / Check Alert",
                        "salary_text": "Not Disclosed",
                        "apply_url": clean_url,
                        "description": plain,
                        "posted_at": headers.get("date", "")[:16],
                    },
                )
    return list(discovered.values())
