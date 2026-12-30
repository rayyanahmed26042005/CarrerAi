"""CareerPilot AI main orchestrator CLI.
Allowed platforms ONLY: naukri, indeed, internshala, linkedin, wellfound, glassdoor, angel.co, idealist.
Includes automatic public web-search fallback for missing priority Edge AI companies
(NVIDIA, Qualcomm, Apple, Samsung, etc.) and continuous job-title taxonomy expansion.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.config import ROOT_DIR, load_env, load_profile_config
from src.db import SupabaseStore
from src.filtering import filter_job
from src.gmail_monitor import scan_recruiter_signals
from src.matcher import score_job
from src.outreach import build_cover_letter, build_form_answers
from src.resume_tailor import generate_tailored_resume
from src.sheets_sync import sync_all_tabs
from src.sources.gmail_alerts import fetch_gmail_alert_jobs
from src.sources.public_apis import fetch_all_public_jobs
from src.sources.web_search import run_priority_web_fallback
from src.taxonomy_expander import suggest_new_titles
from src.telegram_notify import format_telegram_message, send_telegram_digest


def export_xlsx_report(out_path: Path, passed: list[dict[str, Any]], screened_out: list[dict[str, Any]]) -> None:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(bold=True, color="FFFFFF")

    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum.append(["CareerPilot AI — Hyderabad / Remote Job Hunt", ""])
    ws_sum.append(["Allowed Platforms", "Naukri, Indeed, Internshala, LinkedIn, Wellfound, Glassdoor, Angel.co, Idealist"])
    ws_sum.append(["Location Policy", "Hyderabad / Telangana (NO relocation) OR Remote"])
    ws_sum.append(["Passed Strict Filters", len(passed)])
    ws_sum.append(["Screened Out", len(screened_out)])

    ws_pass = wb.create_sheet("DiscoveredJobs")
    headers = ["#", "Priority?", "Title", "Company", "Source", "Location", "Salary", "Score (/100)", "Best Track", "Resume", "Matching Skills", "Missing Skills", "Apply URL"]
    ws_pass.append(headers)
    for c in range(1, len(headers) + 1):
        cell = ws_pass.cell(row=1, column=c)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")
    for idx, j in enumerate(passed, start=1):
        ws_pass.append([
            idx, "YES" if j.get("is_priority_company") else "No",
            j["title"], j["company"], j["source"], j.get("location", ""),
            j.get("salary_text", "Not Disclosed"), j.get("match_score", 0),
            j.get("best_profile_name", ""), j.get("best_resume_key", ""),
            ", ".join(j.get("matching_skills", [])), ", ".join(j.get("missing_skills", [])),
            j["apply_url"],
        ])
        u = ws_pass.cell(row=idx + 1, column=13)
        if str(u.value).startswith("http"):
            u.hyperlink = u.value
            u.font = Font(color="0563C1", underline="single")

    ws_skip = wb.create_sheet("Screened Out")
    ws_skip.append(["#", "Title", "Company", "Source", "Location", "URL", "Exclusion Reason"])
    for idx, s in enumerate(screened_out[:200], start=1):
        ws_skip.append([idx, s["title"], s["company"], s["source"], s.get("location", ""), s["apply_url"], s.get("filter_reason", "")])

    wb.save(str(out_path))
    print(f"[report] saved {out_path} ({len(passed)} passed, {len(screened_out)} screened out)")


def run_pipeline(dry_run: bool = False, report_xlsx: str | None = None, skip_gmail: bool = False) -> dict[str, Any]:
    env = load_env()
    cfg = load_profile_config()
    out_dir = ROOT_DIR / "out"
    tailored_dir = out_dir / "tailored_resumes"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Enforce removal of Remotive, Greenhouse, Lever, Arbeitnow
    raw_jobs = fetch_all_public_jobs(cfg["sources"])

    # 2. Primary discovery: Gmail alerts strictly from the 8 allowed platforms
    if not skip_gmail and env.has_google and not dry_run:
        try:
            raw_jobs.extend(fetch_gmail_alert_jobs(env))
        except Exception as exc:
            print(f"[gmail_alerts] warning: {exc}")

    # 3. Web-search fallback for priority Edge AI companies missing from Naukri/LinkedIn alerts
    fallback_jobs, fallback_companies_searched = run_priority_web_fallback(raw_jobs, cfg)
    raw_jobs.extend(fallback_jobs)

    # Deduplicate
    deduped: dict[str, dict[str, Any]] = {}
    for j in raw_jobs:
        deduped.setdefault(j["dedup_hash"], j)
    raw_jobs = list(deduped.values())

    # 4. Strict filtering (8 platforms, Hyderabad/Remote no-relocation, 6 tracks) + 0-100 scoring
    passed_jobs: list[dict[str, Any]] = []
    screened_out: list[dict[str, Any]] = []
    for job in raw_jobs:
        ok, reason, salary_lpa = filter_job(job, cfg)
        job["filter_reason"] = reason
        job["salary_lpa_min"] = salary_lpa
        if not ok:
            screened_out.append(job)
            continue
        match = score_job(job, cfg)
        job.update(match)
        passed_jobs.append(job)

    passed_jobs.sort(key=lambda x: (bool(x.get("is_priority_company")), x.get("match_score", 0)), reverse=True)

    # 5. Continuously suggest new relevant job-title synonyms
    taxonomy_suggestions = suggest_new_titles(raw_jobs, cfg, out_dir / "taxonomy_suggestions.json")

    # 6. Tailor single-column ATS resumes (PDF, DOCX, LaTeX) + prep applications for top matches
    tailor_floor = float(cfg["filters"].get("tailor_min_score", 55.0))
    resume_versions: list[dict[str, Any]] = []
    applications: list[dict[str, Any]] = []
    store = SupabaseStore(env, bucket=cfg["storage"]["bucket"])

    for orig_name in ("EdgeProfile.tex", "Ai_and_backend.tex"):
        local_orig = ROOT_DIR / "Resumes" / orig_name
        if not local_orig.exists():
            local_orig = ROOT_DIR / "templates" / orig_name
        if local_orig.exists():
            remote = f"{cfg['storage']['originals_prefix']}/{orig_name}"
            uploaded = None if dry_run else store.upload_private_file(local_orig, remote, "application/x-tex")
            resume_versions.append(
                {
                    "version_key": f"original_{orig_name.replace('.tex', '')}",
                    "career_profile_slug": "edge-ai" if "Edge" in orig_name else "ai-ml",
                    "is_original": True,
                    "tex_path": uploaded or str(local_orig),
                    "notes": "Original base resume (never overwritten).",
                }
            )

    for job in passed_jobs[:10]:
        if job.get("match_score", 0) < tailor_floor:
            continue
        rv = generate_tailored_resume(job, job, cfg, tailored_dir)
        if not dry_run and env.has_supabase_storage:
            prefix = f"{cfg['storage']['tailored_prefix']}/{rv['version_key']}"
            rv["tex_path"] = store.upload_private_file(rv["local_tex"], f"{prefix}.tex", "application/x-tex")
            rv["docx_path"] = store.upload_private_file(
                rv["local_docx"],
                f"{prefix}.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
            rv["pdf_path"] = store.upload_private_file(rv["local_pdf"], f"{prefix}.pdf", "application/pdf")
        resume_versions.append(rv)
        applications.append(
            {
                "job_dedup_hash": job["dedup_hash"],
                "title": job["title"],
                "company": job["company"],
                "career_profile_slug": job["best_profile_slug"],
                "resume_version_key": rv["version_key"],
                "status": "prepared_direct_apply",
                "form_answers": build_form_answers(cfg, job, job),
                "cover_letter": build_cover_letter(cfg, job, job),
                "apply_url": job["apply_url"],
            }
        )

    # 7. Scan Gmail inbox for recruiter signals
    signals: list[dict[str, Any]] = []
    if not skip_gmail and env.has_google and not dry_run:
        try:
            signals = scan_recruiter_signals(env)
        except Exception as exc:
            print(f"[gmail_monitor] warning: {exc}")

    # 8. Persist to Supabase PostgreSQL
    db_counts: dict[str, int] = {}
    if not dry_run and env.has_database:
        try:
            db_counts = store.sync_all(cfg, passed_jobs, applications, resume_versions)
        except Exception as exc:
            print(f"[supabase_db] warning: {exc}")

    # 9. Sync all 5 Google Sheets tabs
    sheet_counts: dict[str, int] = {}
    if not dry_run and env.has_sheets:
        try:
            sheet_counts = sync_all_tabs(
                env, passed_jobs, applications, cfg["career_profiles"], resume_versions, []
            )
        except Exception as exc:
            print(f"[sheets] warning: {exc}")

    # 10. Telegram preview / send
    tg_preview = format_telegram_message(
        passed_jobs, len(raw_jobs), len(passed_jobs), sheet_counts, signals,
        fallback_companies_searched=fallback_companies_searched,
        max_jobs=cfg["telegram"].get("max_jobs_in_digest", 12),
    )
    (out_dir / "telegram_preview.html").write_text(tg_preview, encoding="utf-8")

    telegram_sent = False
    if not dry_run and env.has_telegram:
        try:
            telegram_sent = send_telegram_digest(
                env, passed_jobs, len(raw_jobs), len(passed_jobs), sheet_counts, signals,
                fallback_companies_searched=fallback_companies_searched,
                max_jobs=cfg["telegram"].get("max_jobs_in_digest", 12),
            )
        except Exception as exc:
            print(f"[telegram] warning: {exc}")

    if report_xlsx:
        export_xlsx_report(Path(report_xlsx), passed_jobs, screened_out)

    summary = {
        "dry_run": dry_run,
        "allowed_platforms": cfg["sources"]["allowed_platforms"],
        "total_scanned": len(raw_jobs),
        "web_fallback_companies_searched": fallback_companies_searched,
        "web_fallback_hits": len(fallback_jobs),
        "total_passed": len(passed_jobs),
        "total_screened_out": len(screened_out),
        "taxonomy_new_suggestions": len(taxonomy_suggestions),
        "tailored_resumes_generated": sum(1 for r in resume_versions if not r.get("is_original")),
        "gmail_signals": len(signals),
        "db_counts": db_counts,
        "sheet_counts": sheet_counts,
        "telegram_sent": telegram_sent,
        "telegram_preview_path": str(out_dir / "telegram_preview.html"),
    }
    (out_dir / "latest_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CareerPilot AI job automation pipeline.")
    parser.add_argument("--dry-run", action="store_true", help="Skip DB/Sheets/Gmail/Telegram writes")
    parser.add_argument("--skip-gmail", action="store_true", help="Skip Gmail alert and inbox reads")
    parser.add_argument("--report-xlsx", default=None, help="Path to write .xlsx report")
    args = parser.parse_args()
    run_pipeline(dry_run=args.dry_run, report_xlsx=args.report_xlsx, skip_gmail=args.skip_gmail)


if __name__ == "__main__":
    main()
