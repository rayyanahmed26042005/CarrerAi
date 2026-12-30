"""Configurable LLM provider layer (Gemini, OpenAI-compatible, and deterministic local fallback)."""
import json
import logging
from typing import Any
import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


class LLMService:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def provider(self) -> str:
        p = (self.settings.llm_provider or "local_rules").lower()
        if p == "gemini" and not self.settings.gemini_api_key:
            return "local_rules"
        if p == "openai_compatible" and not self.settings.openai_api_key:
            return "local_rules"
        return p

    @property
    def model_name(self) -> str:
        if self.provider == "gemini":
            return self.settings.gemini_model
        if self.provider == "openai_compatible":
            return self.settings.openai_model
        return "deterministic-local-v1"

    def status(self) -> dict[str, Any]:
        return {
            "configured_provider": self.settings.llm_provider,
            "active_provider": self.provider,
            "model": self.model_name,
            "gemini_key_set": bool(self.settings.gemini_api_key),
            "openai_key_set": bool(self.settings.openai_api_key),
        }

    def generate_text(self, prompt: str, system_instruction: str = "", fallback: str = "") -> str:
        active = self.provider
        if active == "local_rules":
            return fallback

        try:
            if active == "gemini":
                return self._call_gemini(prompt, system_instruction)
            if active == "openai_compatible":
                return self._call_openai(prompt, system_instruction)
        except Exception as exc:
            logger.warning("LLM provider %s failed (%s); using deterministic fallback.", active, exc)
            return fallback
        return fallback

    def _call_gemini(self, prompt: str, system_instruction: str) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.gemini_model}:generateContent"
        )
        payload: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2},
        }
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, params={"key": self.settings.gemini_api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
            .strip()
        )

    def _call_openai(self, prompt: str, system_instruction: str) -> str:
        url = f"{self.settings.openai_base_url.rstrip('/')}/chat/completions"
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})
        headers = {"Authorization": f"Bearer {self.settings.openai_api_key}"}
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                url,
                headers=headers,
                json={"model": self.settings.openai_model, "messages": messages, "temperature": 0.2},
            )
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"].strip()


llm_service = LLMService()
