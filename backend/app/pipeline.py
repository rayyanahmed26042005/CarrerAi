"""Standalone Scheduler / Automation Runner (NO web server or hosting required).

Run directly or via Antigravity /automation / Windows Task Scheduler / Cloud Run Job:
    python -m app.pipeline

What it does in one clean pass:
1. Discovers real jobs from permitted public APIs (Remotive, Arbeitnow, enabled Greenhouse/Lever boards).
2. Matches every active job against Rayyan's 5 exact Career Profiles & ALL original/tailored resumes
   (strictly prioritizing Hyderabad or Remote only, fresher / 0 exp / intern / full-time).
3. For top eligible matches, generates truthful ATS-optimized tailored resume versions (PDF/DOCX/LaTeX),
   uploads generated PDF/DOCX/TeX to private Supabase Storage (`careerpilot-resumes`), and records metadata.
4. Prepares application drafts (never double-applies; never runs unauthorized bots on LinkedIn/Naukri/Indeed).
5. Scans Gmail inbox for replies & interview invitations.
6. Syncs all 5 tabs to Google Sheets (`DiscoveredJobs`, `Applications`, `CareerProfiles`, `ResumeVersions`, `Recruiters`).
7. Sends a concise notification-only summary to Telegram (when TELEGRAM_CHAT_ID is set) & optional Gmail daily report.
"""
import logging
from pathlib import Path
from typing import Any

from app.database import SessionLocal
from app.models.enums import EligibilityStatus, MatchClassification
from app.models.job import JobMatch
from app.models.profile import User
from app.services.application import prepare_application
from app.services.ats_engine import optimize_resume_for_job
from app.services.daily_report import dispatch_daily_report
from app.services.gmail_job_alerts import parse_gmail_job_alerts
from app.services.gmail_service import gmail_service
from app.services.job_discovery import discover_all_enabled_sources
from app.services.matching import match_all_active_jobs
from app.services.sheets_service import sheets_service
from app.services.supabase_storage import supabase_storage
from app.services.telegram_bot import telegram_bot

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("careerpilot.pipeline")


def run_standalone_pipeline(limit_per_source: int = 20, max_tailor: int = 3) -> dict[str, Any]:
    db = SessionLocal()
    report: dict[str, Any] = {}
    try:
        user = db.query(User).first()
        if not user:
            raise RuntimeError("Master user profile not found. Run scripts/ingest_real_resumes.py first.")
        if user.automation_paused:
            logger.info("Automation is paused globally; skipping pipeline run.")
            return {"paused": True}

        # 1. Discover genuine jobs from permitted public APIs + Gmail alerts (LinkedIn/Naukri/Indeed/Wellfound)
        logger.info("Step 1: Discovering jobs from enabled public sources + Gmail alerts...")
        disc = discover_all_enabled_sources(db, limit_per_source=limit_per_source)
        gmail_alerts = parse_gmail_job_alerts(db, max_emails=20)
        report["discovery"] = {
            "api_fetched": disc["total_fetched"],
            "api_inserted": disc["total_inserted"],
            "gmail_alerts": gmail_alerts,
        }
        logger.info("Discovery: %s", report["discovery"])

        # 2. Match against all 5 profiles & all resumes (Hyderabad / Remote, fresher/intern)
        logger.info("Step 2: Matching jobs against all profiles & resumes...")
        match_res = match_all_active_jobs(db, user)
        report["matching"] = match_res
        logger.info("Matching: %s", match_res)

        # 3. Tailor ATS resumes + upload to private Supabase Storage + prepare applications (top matches)
        top_matches = (
            db.query(JobMatch)
            .filter(
                JobMatch.eligibility_status == EligibilityStatus.ELIGIBLE,
                JobMatch.classification.in_([MatchClassification.EXCELLENT, MatchClassification.STRONG]),
            )
            .order_by(JobMatch.overall_score.desc())
            .limit(max_tailor)
            .all()
        )
        tailored_items = []
        for m in top_matches:
            job = m.job
            app, app_created = prepare_application(db, user, job)
            if not app_created:
                continue  # Already tailored & prepared — skip duplicate work
            opt = optimize_resume_for_job(db, user, job, base_version=m.best_resume_version, fetch_web=False)
            # Upload generated PDF/DOCX/TeX to private Supabase Storage
            ver_id = opt["tailored_resume_version_id"]
            from app.models.resume import ResumeVersion
            ver = db.query(ResumeVersion).filter(ResumeVersion.id == ver_id).first()
            uploaded_paths = {}
            if ver:
                for fmt, ctype in [
                    ("pdf", "application/pdf"),
                    ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
                    ("tex", "application/x-tex"),
                ]:
                    local_p = getattr(ver, f"{fmt}_path", None)
                    if local_p and Path(local_p).exists():
                        dest = f"generated/{ver_id}/{Path(local_p).name}"
                        up = supabase_storage.upload_bytes(dest, Path(local_p).read_bytes(), ctype)
                        if up.get("uploaded"):
                            uploaded_paths[fmt] = dest
            tailored_items.append({
                "company": job.company,
                "title": job.title,
                "score": m.overall_score,
                "ats_after": opt["compatibility_report"]["modified_estimate"]["total_score"],
                "uploaded": uploaded_paths,
                "url": job.application_url,
            })
        report["tailored_and_prepared"] = tailored_items

        # 4. Scan Gmail inbox for replies / interview invitations
        inbox = gmail_service.list_recent_messages("newer_than:3d", max_results=10)
        report["gmail_scan"] = {"ok": inbox.get("ok"), "count": len(inbox.get("messages", []))}

        # 5. Sync ALL tabs to Google Sheets
        logger.info("Step 5: Syncing to Google Sheets...")
        sheets_res = sheets_service.sync_to_sheets(db)
        report["sheets_sync"] = sheets_res
        logger.info("Sheets sync: %s", sheets_res)

        # 6. Send notification-only Telegram update (if TELEGRAM_CHAT_ID is configured)
        if telegram_bot.owner_chat_id:
            lines = [
                f"📊 <b>CareerPilot Pipeline Update</b>",
                f"Discovered: <b>{disc['total_fetched']}</b> ({disc['total_inserted']} new)",
                f"Eligible: <b>{match_res['eligible']}</b> | Excellent: <b>{match_res['excellent']}</b>",
                f"Tailored & Prepared: <b>{len(tailored_items)}</b>",
                f"Sheets Sync: {'✅ OK' if sheets_res.get('synced') else '⚠️ Failed'}",
            ]
            for it in tailored_items:
                lines.append(f"\n• <b>{it['company']}</b> — {it['title']} ({it['score']}/100)\n  Apply: {it['url']}")
            report["telegram_notification"] = telegram_bot.send_message("\n".join(lines))
        else:
            report["telegram_notification"] = {"sent": False, "reason": "TELEGRAM_CHAT_ID not set in .env"}

        return report
    finally:
        db.close()


if __name__ == "__main__":
    out = run_standalone_pipeline()
    print("PIPELINE_RESULT:", out)
