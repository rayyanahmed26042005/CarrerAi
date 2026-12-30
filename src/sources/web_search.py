"""Sanctioned web-search fallback for priority Edge AI / mobile / silicon companies
(NVIDIA, Qualcomm, Apple, Samsung, MediaTek, ARM, AMD, Intel, etc.) when no posts
are found in Gmail alerts from Naukri/LinkedIn.

Supports official search APIs (NO scraping, NO anti-bot bypassing):
- TAVILY_API_KEY (recommended, https://api.tavily.com/search)
- SERPAPI_KEY (https://serpapi.com/search.json)

If neither search API key is set, it does NOT scrape search engines; instead it
returns direct official careers-portal check links and flags the missing companies
so Telegram notifies you cleanly.
"""

from __future__ import annotations

import os
from typing import Any

import requests

from src.sources.public_apis import make_dedup_hash

OFFICIAL_CAREERS_URLS = {
    "NVIDIA": "https://jobs.nvidia.com/careers?location=Hyderabad",
    "Qualcomm": "https://careers.qualcomm.com/careers?location=Hyderabad",
    "Apple": "https://jobs.apple.com/en-in/search?location=hyderabad-HY1",
    "Samsung": "https://www.samsung.com/in/about-us/careers/",
    "MediaTek": "https://careers.mediatek.com/",
    "ARM": "https://careers.arm.com/",
    "AMD": "https://careers.amd.com/",
    "Intel": "https://jobs.intel.com/",
    "Google": "https://www.google.com/about/careers/applications/jobs/results/?location=India",
    "Microsoft": "https://jobs.careers.microsoft.com/global/en/search?lc=India",
}


def find_missing_priority_companies(
    existing_jobs: list[dict[str, Any]], priority_companies: list[str]
) -> list[str]:
    found_blob = " ".join(
        f"{j.get('company', '')} {j.get('title', '')}".lower() for j in existing_jobs
    )
    return [c for c in priority_companies if c.lower() not in found_blob]


EXCLUDE_DOMAINS = [
    "facebook.com", "instagram.com", "twitter.com", "x.com", "youtube.com",
    "reddit.com", "blogspot.com", "quora.com", "pinterest.com", "scribd.com",
    "swejoblists.com", "medium.com",
]


def _search_tavily(query: str, api_key: str, max_results: int) -> list[dict[str, str]]:
    resp = requests.post(
        "https://api.tavily.com/search",
        json={
            "api_key": api_key,
            "query": query,
            "max_results": max_results,
            "exclude_domains": EXCLUDE_DOMAINS,
        },
        timeout=15,
    )
    resp.raise_for_status()
    out = []
    for r in resp.json().get("results", []):
        u = (r.get("url") or "").lower()
        if "/posts/" in u or any(d in u for d in EXCLUDE_DOMAINS):
            continue
        out.append({"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")})
    return out


def _search_serpapi(query: str, api_key: str, max_results: int) -> list[dict[str, str]]:
    resp = requests.get(
        "https://serpapi.com/search.json",
        params={"q": query, "gl": "in", "hl": "en", "num": max_results, "api_key": api_key},
        timeout=15,
    )
    resp.raise_for_status()
    return [
        {"title": r.get("title", ""), "url": r.get("link", ""), "snippet": r.get("snippet", "")}
        for r in resp.json().get("organic_results", [])[:max_results]
    ]


def search_web_for_company(company: str, max_results: int = 5) -> list[dict[str, Any]]:
    tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
    serp_key = os.getenv("SERPAPI_KEY", "").strip()
    query = (
        f'"{company}" ("intern" OR "2027" OR "fresher" OR "new grad") '
        f'("India" OR "Hyderabad" OR "Bengaluru") ("AI" OR "Edge" OR "Embedded" OR "Firmware" OR "Software" OR "C++")'
    )
    raw_results: list[dict[str, str]] = []
    provider = ""

    if tavily_key:
        provider = "Tavily"
        try:
            raw_results = _search_tavily(query, tavily_key, max_results)
        except Exception as exc:
            print(f"[web_search:tavily:{company}] warning: {exc}")
    elif serp_key:
        provider = "SerpAPI"
        try:
            raw_results = _search_serpapi(query, serp_key, max_results)
        except Exception as exc:
            print(f"[web_search:serpapi:{company}] warning: {exc}")
    else:
        # No search API configured — return official careers portal watchlink (no scraping!)
        portal = OFFICIAL_CAREERS_URLS.get(company)
        if not portal:
            return []
        return [
            {
                "dedup_hash": make_dedup_hash(company, f"{company} Careers Watchlink", portal),
                "source": "Web Search Fallback (Official Portal)",
                "title": f"{company} — Official Hyderabad Careers Check (Edge AI / Intern / 2027)",
                "company": company,
                "location": "Hyderabad, Telangana",
                "work_mode": "Hyderabad / Remote (Verify)",
                "salary_text": "Not Disclosed",
                "apply_url": portal,
                "description": (
                    f"No {company} job post found in Naukri/LinkedIn Gmail alerts. "
                    f"Add TAVILY_API_KEY or SERPAPI_KEY for live automated web-search results."
                ),
                "posted_at": "",
                "is_priority_company": True,
                "fallback_notice": "No search API key configured; linking official careers portal.",
            }
        ]

    hits: list[dict[str, Any]] = []
    for r in raw_results:
        url = r.get("url", "").strip()
        title = r.get("title", "").strip()
        if not (url.startswith("http") and title):
            continue
        hits.append(
            {
                "dedup_hash": make_dedup_hash(company, title, url),
                "source": f"Web Search Fallback ({provider})",
                "title": title[:160],
                "company": company,
                "location": "Hyderabad / Remote (verify on employer page)",
                "work_mode": "Remote" if "remote" in r.get("snippet", "").lower() else "Hyderabad (Verify)",
                "salary_text": "Not Disclosed",
                "apply_url": url,
                "description": r.get("snippet", ""),
                "posted_at": "",
                "is_priority_company": True,
                "fallback_notice": f"No {company} post found in Naukri/LinkedIn Gmail alerts; found via {provider}.",
            }
        )
    return hits


def run_priority_web_fallback(
    existing_jobs: list[dict[str, Any]],
    cfg: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    scfg = cfg.get("sources", {})
    if not scfg.get("web_search_fallback_enabled", True):
        return [], []
    priority = cfg.get("priority_companies", [])
    missing = find_missing_priority_companies(existing_jobs, priority)
    limit = int(scfg.get("web_search_priority_limit", 8))
    max_per = int(scfg.get("web_search_max_results_per_query", 5))
    collected: list[dict[str, Any]] = []
    searched: list[str] = []
    for comp in missing[:limit]:
        searched.append(comp)
        collected.extend(search_web_for_company(comp, max_results=max_per))
    return collected, searched
