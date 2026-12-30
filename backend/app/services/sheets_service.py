"""Google Sheets sync service supporting OAuth2 API (Cloud Run) and connected `gsheets` CLI bridge."""
import shutil
import subprocess
from typing import Any
import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.application import Application
from app.models.job import Job, JobMatch
from app.models.outreach import Recruiter
from app.models.profile import CareerProfile
from app.models.resume import ResumeVersion


class SheetsService:
    def __init__(self) -> None:
        self.settings = get_settings()

    def _has_oauth(self) -> bool:
        return bool(
            self.settings.google_client_id
            and self.settings.google_client_secret
            and self.settings.effective_sheets_refresh_token
            and self.settings.google_sheets_spreadsheet_id
        )

    def _has_cli(self) -> bool:
        return bool(self.settings.use_plugin_cli_bridge and shutil.which("gsheets"))

    def status(self) -> dict[str, Any]:
        return {
            "connected": self._has_oauth() or self._has_cli(),
            "mode": "oauth2" if self._has_oauth() else ("plugin_cli" if self._has_cli() else "unconfigured"),
            "spreadsheet_id_set": bool(self.settings.google_sheets_spreadsheet_id),
            "cli_available": self._has_cli(),
        }

    def build_sync_rows(self, db: Session) -> dict[str, list[list[str]]]:
        """Builds clean, deduplicated rows keyed by stable IDs for all reporting tabs."""
        jobs = db.query(Job).order_by(Job.created_at.desc()).limit(500).all()
        job_rows = [["Job ID", "Dedup Key", "Company", "Title", "Location", "Source", "Score", "Classification", "Eligibility", "Best Resume Version", "URL", "Status"]]
        for j in jobs:
            m: JobMatch | None = j.match_summary
            job_rows.append([
                j.id,
                j.dedup_key[:16],
                j.company,
                j.title,
                j.location or "",
                j.source_name,
                str(m.overall_score) if m else "",
                m.classification.value if m else "",
                m.eligibility_status.value if m else "",
                m.best_resume_version_id or "" if m else "",
                j.application_url,
                j.status.value,
            ])

        apps = db.query(Application).order_by(Application.created_at.desc()).limit(500).all()
        app_rows = [["Application ID", "Job ID", "Company", "Title", "Status", "Career Profile", "Resume Version", "Applied At", "Notes"]]
        for a in apps:
            app_rows.append([
                a.id,
                a.job_id,
                a.job.company if a.job else "",
                a.job.title if a.job else "",
                a.status.value,
                a.career_profile.name if a.career_profile else "",
                a.resume_version.label if a.resume_version else "",
                a.applied_at.isoformat() if a.applied_at else "",
                (a.notes or "")[:200],
            ])

        profiles = db.query(CareerProfile).filter(CareerProfile.is_deleted.is_(False)).all()
        prof_rows = [["Profile ID", "Name", "Slug", "Target Roles", "Priority", "Active"]]
        for p in profiles:
            prof_rows.append([p.id, p.name, p.slug, ", ".join(p.target_roles or []), str(p.priority), str(p.is_active)])

        resumes = db.query(ResumeVersion).filter(ResumeVersion.is_deleted.is_(False)).all()
        res_rows = [["Version ID", "Resume Name", "Version #", "Label", "Tailored", "Approved", "ATS Score"]]
        for v in resumes:
            res_rows.append([v.id, v.resume.name if v.resume else "", str(v.version_number), v.label, str(v.is_tailored), str(v.is_approved), str(v.ats_score or "")])

        recs = db.query(Recruiter).order_by(Recruiter.created_at.desc()).limit(500).all()
        rec_rows = [["Recruiter ID", "Name", "Title", "Company", "Email", "LinkedIn", "Confidence", "Verified", "Do Not Contact"]]
        for r in recs:
            rec_rows.append([r.id, r.full_name, r.title or "", r.company, r.email or "", r.linkedin_url or "", str(r.confidence_score), str(r.is_verified), str(r.do_not_contact)])

        return {
            "DiscoveredJobs": job_rows,
            "Applications": app_rows,
            "CareerProfiles": prof_rows,
            "ResumeVersions": res_rows,
            "Recruiters": rec_rows,
        }

    def sync_to_sheets(self, db: Session) -> dict[str, Any]:
        tabs = self.build_sync_rows(db)
        counts = {k: len(v) - 1 for k, v in tabs.items()}

        if not self._has_oauth():
            return {
                "synced": False,
                "mode": "dry_run_export",
                "reason": "GOOGLE_SHEETS_SPREADSHEET_ID or OAuth credentials not configured in backend.",
                "row_counts": counts,
            }

        try:
            with httpx.Client(timeout=15.0) as client:
                tok_resp = client.post(
                    "https://oauth2.googleapis.com/token",
                    data={
                        "client_id": self.settings.google_client_id,
                        "client_secret": self.settings.google_client_secret,
                        "refresh_token": self.settings.effective_sheets_refresh_token,
                        "grant_type": "refresh_token",
                    },
                )
                tok_resp.raise_for_status()
                token = tok_resp.json()["access_token"]

                sid = self.settings.google_sheets_spreadsheet_id
                headers = {"Authorization": f"Bearer {token}"}

                # Auto-create missing tabs so sync never fails on a blank spreadsheet
                meta_resp = client.get(
                    f"https://sheets.googleapis.com/v4/spreadsheets/{sid}?fields=sheets.properties.title",
                    headers=headers,
                )
                meta_resp.raise_for_status()
                existing_titles = {
                    sh["properties"]["title"] for sh in meta_resp.json().get("sheets", [])
                }
                add_requests = [
                    {"addSheet": {"properties": {"title": tab_name}}}
                    for tab_name in tabs.keys()
                    if tab_name not in existing_titles
                ]
                if add_requests:
                    client.post(
                        f"https://sheets.googleapis.com/v4/spreadsheets/{sid}:batchUpdate",
                        headers=headers,
                        json={"requests": add_requests},
                    ).raise_for_status()

                for tab_name, rows in tabs.items():
                    # Clear stale rows before writing so purged/filtered jobs disappear from the sheet too
                    client.post(
                        f"https://sheets.googleapis.com/v4/spreadsheets/{sid}/values/{tab_name}!A1:Z1000:clear",
                        headers=headers,
                        json={},
                    ).raise_for_status()
                    url = f"https://sheets.googleapis.com/v4/spreadsheets/{sid}/values/{tab_name}!A1?valueInputOption=USER_ENTERED"
                    client.put(
                        url,
                        headers=headers,
                        json={"values": rows},
                    ).raise_for_status()
            return {"synced": True, "mode": "oauth2", "row_counts": counts, "tabs_created": [r["addSheet"]["properties"]["title"] for r in add_requests]}
        except Exception as exc:
            return {"synced": False, "mode": "oauth2", "error": str(exc), "row_counts": counts}


sheets_service = SheetsService()
