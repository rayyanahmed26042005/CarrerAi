"""Sends concise Telegram updates via @ByteGobot with top matches,
priority Edge AI company flags, web-search fallback notices, direct apply links, and sync status.
"""

from __future__ import annotations

from typing import Any

import requests

from src.config import EnvSettings


def format_telegram_message(
    top_jobs: list[dict[str, Any]],
    total_scanned: int,
    total_passed: int,
    sheet_counts: dict[str, int],
    signals: list[dict[str, Any]],
    fallback_companies_searched: list[str] | None = None,
    max_jobs: int = 12,
) -> str:
    lines = [
        "<b>CareerPilot AI — Hyderabad / Remote Sync</b>",
        "Platforms: Naukri, Indeed, Internshala, LinkedIn, Wellfound, Glassdoor, Angel.co, Idealist",
        f"Scanned: {total_scanned} | Passed strict filters: {total_passed}",
    ]
    if fallback_companies_searched:
        lines.append(
            "Web-search fallback checked (missing in alerts): "
            + ", ".join(fallback_companies_searched)
        )
    if sheet_counts:
        lines.append("Sheets synced: " + ", ".join(f"{k}={v}" for k, v in sheet_counts.items()))
    if signals:
        interviews = sum(1 for s in signals if s["signal"] == "INTERVIEW_SIGNAL")
        rejections = sum(1 for s in signals if s["signal"] == "REJECTION_SIGNAL")
        lines.append(f"Gmail signals: {interviews} interview, {rejections} rejection")

    lines.append("\n<b>Top Matches (Direct Apply Links):</b>")
    if not top_jobs:
        lines.append("• No new matching roles passed strict filters in this run.")
    else:
        for i, job in enumerate(top_jobs[:max_jobs], start=1):
            badge = " [PRIORITY]" if job.get("is_priority_company") else ""
            fb = " [WEB FALLBACK]" if str(job.get("source", "")).startswith("Web Search Fallback") else ""
            lines.append(
                f"{i}.{badge}{fb} <b>{job['title']}</b> — {job['company']} "
                f"({job.get('match_score', 0):.0f}/100, {job.get('best_profile_name', '')})\n"
                f"   {job.get('location', '')} | {job.get('salary_text', 'Not Disclosed')}\n"
                f"   {job['apply_url']}"
            )
    return "\n".join(lines)[:4000]


def send_telegram_digest(
    env: EnvSettings,
    top_jobs: list[dict[str, Any]],
    total_scanned: int,
    total_passed: int,
    sheet_counts: dict[str, int],
    signals: list[dict[str, Any]],
    fallback_companies_searched: list[str] | None = None,
    max_jobs: int = 12,
) -> bool:
    if not env.has_telegram:
        return False

    text = format_telegram_message(
        top_jobs, total_scanned, total_passed, sheet_counts, signals,
        fallback_companies_searched=fallback_companies_searched,
        max_jobs=max_jobs,
    )
    resp = requests.post(
        f"https://api.telegram.org/bot{env.telegram_bot_key}/sendMessage",
        json={
            "chat_id": env.telegram_chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=15,
    )
    resp.raise_for_status()
    return True
