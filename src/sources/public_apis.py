"""Platform policy guard & helpers.
ONLY these 8 platforms are permitted:
  naukri, indeed, internshala, linkedin, wellfound, glassdoor, angel.co, idealist
(All other platforms — Remotive, Greenhouse, Lever, Arbeitnow — are disabled/removed.)
No unauthorized bots scrape login-gated platforms; alerts arrive via Gmail OAuth,
with public web search fallback strictly for missing priority Edge AI companies.
"""

from __future__ import annotations

import hashlib
import html
import re
from typing import Any
from urllib.parse import urlparse

ALLOWED_PLATFORMS = (
    "naukri",
    "indeed",
    "internshala",
    "linkedin",
    "wellfound",
    "glassdoor",
    "angel.co",
    "idealist",
)

ALLOWED_DOMAINS = (
    "naukri.com",
    "indeed.com",
    "internshala.com",
    "linkedin.com",
    "wellfound.com",
    "glassdoor.co.in",
    "glassdoor.com",
    "angel.co",
    "idealist.org",
)


def strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def make_dedup_hash(company: str, title: str, url: str) -> str:
    norm = f"{company.strip().lower()}|{title.strip().lower()}|{url.split('?')[0].strip().lower()}"
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]


def detect_allowed_platform(url: str) -> str | None:
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return None
    for domain in ALLOWED_DOMAINS:
        if host == domain or host.endswith("." + domain):
            if "glassdoor" in domain:
                return "glassdoor"
            if domain == "angel.co":
                return "angel.co"
            return domain.split(".")[0]
    return None


def is_platform_allowed(url: str, source: str = "", allow_web_fallback: bool = True) -> bool:
    if allow_web_fallback and source.startswith("Web Search Fallback"):
        return True
    plat = detect_allowed_platform(url)
    return plat is not None and plat in ALLOWED_PLATFORMS


def fetch_all_public_jobs(sources_cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Enforces removal of Remotive, Greenhouse, Lever, and Arbeitnow."""
    for blocked in ("arbeitnow_enabled", "remotive_enabled", "greenhouse_enabled", "lever_enabled"):
        if sources_cfg.get(blocked):
            raise RuntimeError(
                f"Platform toggle '{blocked}' is disabled. Only {list(ALLOWED_PLATFORMS)} are allowed."
            )
    return []
