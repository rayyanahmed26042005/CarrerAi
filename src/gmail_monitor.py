"""Scans Gmail inbox for recruiter replies, interview invites, and rejection signals."""

from __future__ import annotations

import re
from typing import Any

from src.config import EnvSettings
from src.sources.gmail_alerts import build_google_credentials

INTERVIEW_RE = re.compile(r"\b(interview|assessment|coding challenge|online test|hackerrank|shortlisted|schedule a call|next round)\b", re.I)
REJECTION_RE = re.compile(r"\b(unfortunately|not moving forward|regret to inform|other candidates|position has been filled|unable to proceed)\b", re.I)
REPLY_RE = re.compile(r"\b(thank you for applying|application received|recruiter|hiring manager|talent acquisition)\b", re.I)


def scan_recruiter_signals(env: EnvSettings, max_messages: int = 30) -> list[dict[str, Any]]:
    if not env.has_google:
        return []
    from googleapiclient.discovery import build

    creds = build_google_credentials(env)
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    query = "(interview OR assessment OR shortlisted OR unfortunately OR 'application received' OR 'thank you for applying') newer_than:14d"
    res = service.users().messages().list(userId="me", q=query, maxResults=max_messages).execute()
    signals: list[dict[str, Any]] = []

    for meta in res.get("messages", []):
        msg = service.users().messages().get(userId="me", id=meta["id"], format="metadata", metadataHeaders=["From", "Subject", "Date"]).execute()
        headers = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}
        subject = headers.get("subject", "")
        snippet = msg.get("snippet", "")
        blob = f"{subject} {snippet}"

        if INTERVIEW_RE.search(blob):
            sig = "INTERVIEW_SIGNAL"
        elif REJECTION_RE.search(blob):
            sig = "REJECTION_SIGNAL"
        elif REPLY_RE.search(blob):
            sig = "APPLICATION_ACK"
        else:
            continue

        signals.append(
            {
                "from": headers.get("from", ""),
                "subject": subject,
                "date": headers.get("date", ""),
                "signal": sig,
                "snippet": snippet[:240],
            }
        )
    return signals
