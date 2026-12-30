"""Gmail integration service supporting OAuth2 API (Cloud Run) and connected `gmail` CLI bridge."""
import base64
import json
import shutil
import subprocess
import tempfile
from email.message import EmailMessage as PyEmailMessage
from pathlib import Path
from typing import Any
import httpx

from app.config import get_settings


class GmailService:
    def __init__(self) -> None:
        self.settings = get_settings()

    def _has_oauth(self) -> bool:
        return bool(
            self.settings.google_client_id
            and self.settings.google_client_secret
            and self.settings.effective_gmail_refresh_token
        )

    def _has_cli(self) -> bool:
        return bool(self.settings.use_plugin_cli_bridge and shutil.which("gmail"))

    def status(self) -> dict[str, Any]:
        if self._has_oauth():
            return {"connected": True, "mode": "oauth2", "cli_available": self._has_cli()}
        if self._has_cli():
            return {"connected": True, "mode": "plugin_cli", "cli_available": True}
        return {
            "connected": False,
            "mode": "unconfigured",
            "cli_available": False,
            "message": "Configure GOOGLE_CLIENT_ID/SECRET/REFRESH_TOKEN for Cloud Run, or run with connected Antigravity Gmail plugin.",
        }

    def _get_oauth_access_token(self) -> str:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": self.settings.google_client_id,
                    "client_secret": self.settings.google_client_secret,
                    "refresh_token": self.settings.effective_gmail_refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            r.raise_for_status()
            return r.json()["access_token"]

    def create_draft(self, to_email: str, subject: str, body: str) -> dict[str, Any]:
        if self._has_oauth():
            try:
                token = self._get_oauth_access_token()
                msg = PyEmailMessage()
                msg["To"] = to_email
                msg["Subject"] = subject
                msg.set_content(body)
                raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
                with httpx.Client(timeout=15.0) as client:
                    r = client.post(
                        "https://gmail.googleapis.com/gmail/v1/users/me/drafts",
                        headers={"Authorization": f"Bearer {token}"},
                        json={"message": {"raw": raw}},
                    )
                    r.raise_for_status()
                    data = r.json()
                return {"ok": True, "mode": "oauth2", "draft_id": data.get("id")}
            except Exception as exc:
                return {"ok": False, "mode": "oauth2", "error": str(exc)}

        if self._has_cli():
            try:
                with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as tmp:
                    tmp.write(body)
                    tmp_path = tmp.name
                proc = subprocess.run(
                    ["gmail", "mutate", "create-draft", "--to", to_email, "--subject", subject, "--md", "--body-file", tmp_path],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                Path(tmp_path).unlink(missing_ok=True)
                if proc.returncode == 0:
                    return {"ok": True, "mode": "plugin_cli", "output": proc.stdout.strip()}
                return {"ok": False, "mode": "plugin_cli", "error": proc.stderr.strip() or proc.stdout.strip()}
            except Exception as exc:
                return {"ok": False, "mode": "plugin_cli", "error": str(exc)}

        return {
            "ok": False,
            "mode": "unconfigured",
            "error": "Gmail is not configured in this backend process. Draft saved locally in PostgreSQL/SQLite.",
        }

    def list_drafts(self, max_results: int = 10) -> dict[str, Any]:
        if self._has_cli():
            try:
                proc = subprocess.run(
                    ["gmail", "readonly", "drafts", "--json", "--max", str(max_results)],
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                if proc.returncode == 0:
                    return {"ok": True, "mode": "plugin_cli", "data": json.loads(proc.stdout or "[]")}
                return {"ok": False, "mode": "plugin_cli", "error": proc.stderr.strip() or proc.stdout.strip()}
            except Exception as exc:
                return {"ok": False, "mode": "plugin_cli", "error": str(exc)}
        return {"ok": False, "mode": "unconfigured", "error": "No Gmail credentials available."}

    def send_email(self, to_email: str, subject: str, body: str) -> dict[str, Any]:
        """Sends an email via Gmail OAuth2 (used for owner daily reports & explicitly approved messages)."""
        if not self._has_oauth():
            return {"ok": False, "mode": "unconfigured", "error": "Gmail OAuth2 not configured."}
        try:
            token = self._get_oauth_access_token()
            msg = PyEmailMessage()
            msg["To"] = to_email
            msg["Subject"] = subject
            msg.set_content(body)
            raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
            with httpx.Client(timeout=15.0) as client:
                r = client.post(
                    "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"raw": raw},
                )
                r.raise_for_status()
                data = r.json()
            return {"ok": True, "mode": "oauth2", "message_id": data.get("id"), "thread_id": data.get("threadId")}
        except Exception as exc:
            return {"ok": False, "mode": "oauth2", "error": str(exc)}

    def list_recent_messages(self, query: str = "newer_than:7d", max_results: int = 15) -> dict[str, Any]:
        """Lists recent Gmail message metadata/snippets via OAuth2 for reply & interview detection."""
        if not self._has_oauth():
            return {"ok": False, "mode": "unconfigured", "error": "Gmail OAuth2 not configured."}
        try:
            token = self._get_oauth_access_token()
            headers = {"Authorization": f"Bearer {token}"}
            with httpx.Client(timeout=20.0) as client:
                r = client.get(
                    "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                    headers=headers,
                    params={"q": query, "maxResults": max_results},
                )
                if r.status_code == 403:
                    return {
                        "ok": False,
                        "mode": "oauth2",
                        "error": "Insufficient Gmail scope for reading messages (403). Add gmail.readonly scope to refresh token.",
                    }
                r.raise_for_status()
                refs = r.json().get("messages", [])
                items = []
                for ref in refs:
                    mr = client.get(
                        f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{ref['id']}",
                        headers=headers,
                        params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]},
                    )
                    if mr.status_code != 200:
                        continue
                    md = mr.json()
                    hdrs = {h["name"].lower(): h["value"] for h in md.get("payload", {}).get("headers", [])}
                    items.append({
                        "id": md.get("id"),
                        "thread_id": md.get("threadId"),
                        "from": hdrs.get("from", ""),
                        "subject": hdrs.get("subject", ""),
                        "date": hdrs.get("date", ""),
                        "snippet": md.get("snippet", ""),
                    })
            return {"ok": True, "mode": "oauth2", "messages": items}
        except Exception as exc:
            return {"ok": False, "mode": "oauth2", "error": str(exc)}


gmail_service = GmailService()
