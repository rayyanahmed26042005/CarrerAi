"""Private Supabase Storage service for original resumes and generated PDF/DOCX/LaTeX files.

Uses SUPABASE_SERVICE_ROLE_KEY strictly on the backend (never exposed to clients).
Falls back gracefully to local filesystem metadata reporting when unconfigured.
"""
import logging
from typing import Any
import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


class SupabaseStorageService:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def configured(self) -> bool:
        return bool(self.settings.supabase_url and self.settings.supabase_service_role_key)

    @property
    def bucket(self) -> str:
        return self.settings.supabase_storage_bucket

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        h = {
            "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
            "apikey": self.settings.supabase_service_role_key,
        }
        if content_type:
            h["Content-Type"] = content_type
        return h

    def status(self) -> dict[str, Any]:
        return {
            "configured": self.configured,
            "supabase_url_set": bool(self.settings.supabase_url),
            "service_role_key_set": bool(self.settings.supabase_service_role_key),
            "bucket": self.bucket,
            "private": True,
            "note": None if self.configured else "Set SUPABASE_SERVICE_ROLE_KEY in .env to enable private Supabase Storage uploads/signed URLs.",
        }

    def ensure_private_bucket(self) -> dict[str, Any]:
        if not self.configured:
            return {"ok": False, "error": "SUPABASE_SERVICE_ROLE_KEY not configured."}
        url = f"{self.settings.supabase_url.rstrip('/')}/storage/v1/bucket"
        try:
            with httpx.Client(timeout=15.0) as client:
                r = client.get(f"{url}/{self.bucket}", headers=self._headers())
                if r.status_code == 200:
                    return {"ok": True, "bucket": self.bucket, "created": False}
                c = client.post(
                    url,
                    headers=self._headers("application/json"),
                    json={"id": self.bucket, "name": self.bucket, "public": False},
                )
                c.raise_for_status()
                return {"ok": True, "bucket": self.bucket, "created": True}
        except Exception as exc:
            logger.warning("ensure_private_bucket failed: %s", exc)
            return {"ok": False, "error": str(exc)}

    def upload_bytes(self, object_path: str, data: bytes, content_type: str = "application/octet-stream") -> dict[str, Any]:
        if not self.configured:
            return {"uploaded": False, "reason": "SUPABASE_SERVICE_ROLE_KEY not configured."}
        clean_path = object_path.lstrip("/")
        url = f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{self.bucket}/{clean_path}"
        try:
            with httpx.Client(timeout=30.0) as client:
                r = client.post(url, headers={**self._headers(content_type), "x-upsert": "true"}, content=data)
                r.raise_for_status()
            return {"uploaded": True, "bucket": self.bucket, "storage_path": clean_path}
        except Exception as exc:
            logger.warning("Supabase Storage upload failed: %s", exc)
            return {"uploaded": False, "error": str(exc)}

    def create_signed_url(self, object_path: str, expires_in: int = 300) -> dict[str, Any]:
        if not self.configured:
            return {"ok": False, "error": "SUPABASE_SERVICE_ROLE_KEY not configured."}
        clean_path = object_path.lstrip("/")
        url = f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/sign/{self.bucket}/{clean_path}"
        try:
            with httpx.Client(timeout=15.0) as client:
                r = client.post(url, headers=self._headers("application/json"), json={"expiresIn": expires_in})
                r.raise_for_status()
                signed = r.json().get("signedURL")
            return {"ok": True, "signed_url": f"{self.settings.supabase_url.rstrip('/')}/storage/v1{signed}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}


supabase_storage = SupabaseStorageService()
