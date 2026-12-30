"""Syncs all 5 tabs in the existing CarrerAi Google Sheet using its exact header schema
(clearing stale rows before writing):
  DiscoveredJobs, Applications, CareerProfiles, ResumeVersions, Recruiters.
"""

from __future__ import annotations

from typing import Any

from src.config import EnvSettings
from src.sources.gmail_alerts import build_google_credentials

TABS = ["DiscoveredJobs", "Applications", "CareerProfiles", "ResumeVersions", "Recruiters"]


def _ensure_tabs(service: Any, spreadsheet_id: str) -> None:
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    existing = {s["properties"]["title"] for s in meta.get("sheets", [])}
    reqs = [
        {"addSheet": {"properties": {"title": tab}}}
        for tab in TABS
        if tab not in existing
    ]
    if reqs:
        service.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": reqs}).execute()


def _classify(score: float) -> str:
    if score >= 75:
        return "STRONG_MATCH"
    if score >= 55:
        return "GOOD_MATCH"
    if score >= 40:
        return "POTENTIAL"
    return "LOW_MATCH"


def sync_all_tabs(
    env: EnvSettings,
    jobs: list[dict[str, Any]],
    applications: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    resume_versions: list[dict[str, Any]],
    recruiters: list[dict[str, Any]],
) -> dict[str, int]:
    if not env.has_sheets:
        return {}
    from googleapiclient.discovery import build

    creds = build_google_credentials(env)
    service = build("sheets", "v4", credentials=creds, cache_discovery=False)
    sid = env.google_sheets_spreadsheet_id
    _ensure_tabs(service, sid)

    payloads = {
        "DiscoveredJobs": [
            ["Job ID", "Dedup Key", "Company", "Title", "Location", "Source", "Score", "Classification", "Eligibility", "Best Resume Version", "URL", "Status"]
        ] + [
            [
                j.get("dedup_hash", ""), j.get("dedup_hash", ""), j.get("company", ""),
                j.get("title", ""), j.get("location", ""), j.get("source", ""),
                j.get("match_score", 0), _classify(float(j.get("match_score", 0))),
                j.get("filter_reason", "PASS"), j.get("best_resume_key", ""),
                j.get("apply_url", ""), j.get("status", "discovered"),
            ]
            for j in jobs
        ],
        "Applications": [
            ["Application ID", "Job ID", "Company", "Title", "Status", "Career Profile", "Resume Version", "Applied At", "Notes"]
        ] + [
            [
                a.get("job_dedup_hash", ""), a.get("job_dedup_hash", ""), a.get("company", ""),
                a.get("title", ""), a.get("status", "prepared_direct_apply"),
                a.get("career_profile_slug", ""), a.get("resume_version_key", ""),
                a.get("applied_at", ""), a.get("last_email_signal", ""),
            ]
            for a in applications
        ],
        "CareerProfiles": [
            ["Profile ID", "Name", "Slug", "Target Roles", "Priority", "Active"]
        ] + [
            [
                p.get("slug", ""), p.get("name", ""), p.get("slug", ""),
                ", ".join(p.get("target_titles", [])[:12]), idx, "TRUE",
            ]
            for idx, p in enumerate(profiles, start=1)
        ],
        "ResumeVersions": [
            ["Version ID", "Resume Name", "Version #", "Label", "Tailored", "Approved", "ATS Score"]
        ] + [
            [
                r.get("version_key", ""), r.get("career_profile_slug", ""),
                "1" if r.get("is_original") else "2",
                r.get("notes", "")[:120],
                "FALSE" if r.get("is_original") else "TRUE",
                "FALSE",
                r.get("after_ats_estimate", ""),
            ]
            for r in resume_versions
        ],
        "Recruiters": [
            ["Recruiter ID", "Name", "Title", "Company", "Email", "LinkedIn", "Confidence", "Verified", "Do Not Contact"]
        ] + [
            [
                rec.get("id", ""), rec.get("contact_name", ""), rec.get("title", ""),
                rec.get("company", ""), rec.get("email", ""), rec.get("linkedin_url", ""),
                rec.get("confidence", ""), str(rec.get("verified", True)).upper(),
                str(rec.get("do_not_contact", False)).upper(),
            ]
            for rec in recruiters
        ],
    }

    counts: dict[str, int] = {}
    for tab, rows in payloads.items():
        service.spreadsheets().values().clear(spreadsheetId=sid, range=f"{tab}!A:Z", body={}).execute()
        service.spreadsheets().values().update(
            spreadsheetId=sid,
            range=f"{tab}!A1",
            valueInputOption="RAW",
            body={"values": rows},
        ).execute()
        counts[tab] = max(0, len(rows) - 1)
    return counts
