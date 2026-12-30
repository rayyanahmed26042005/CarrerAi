"""Strict CareerPilot AI job filter.
Keeps only:
- Platform: ONLY naukri, indeed, internshala, linkedin, wellfound, glassdoor, angel.co, idealist
  (plus Web Search Fallback exclusively for missing priority Edge AI companies)
- Location: Hyderabad / Telangana (NO RELOCATION to other cities) OR Remote (India-compatible)
- Level: Fresher / 0 years (Internships, 2027 batch, entry-level full-time)
- Salary: >= 6 LPA when listed (keeps undisclosed salaries & stipends)
- Tracks: 6 expanded career-profile tracks & synonyms
"""

from __future__ import annotations

import re
from typing import Any

from src.sources.public_apis import is_platform_allowed

LPA_RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|to|–)?\s*(\d+(?:\.\d+)?)?\s*lpa\b", re.I)
MONTHLY_INR_RE = re.compile(r"(?:₹|rs\.?|inr)\s*(\d[\d,]*)\s*(k)?\s*(?:/|\s*per\s*)(?:mo|month)", re.I)
USD_YEAR_RE = re.compile(r"\$\s*(\d[\d,]*)\s*(k)?(?:\s*-\s*\$?\s*(\d[\d,]*)\s*(k)?)?", re.I)
MIN_YRS_RE = re.compile(r"\b(\d+)\s*\+?\s*(?:-\s*\d+\s*)?(?:years?|yrs?)\s+(?:of\s+)?experience\b", re.I)


def parse_salary_lpa(salary_text: str, description: str = "") -> tuple[float | None, bool]:
    """Return (min_annual_lpa_or_none, is_stipend)."""
    blob = f"{salary_text} {description[:800]}"
    is_stipend = bool(re.search(r"\bstipend\b|/mo|per month", blob, re.I))

    m_lpa = LPA_RANGE_RE.search(salary_text or "")
    if m_lpa:
        vals = [float(v) for v in m_lpa.groups() if v]
        return (min(vals) if vals else None), False

    m_mo = MONTHLY_INR_RE.search(salary_text or "")
    if m_mo:
        num = float(m_mo.group(1).replace(",", ""))
        if m_mo.group(2):
            num *= 1000
        return round((num * 12) / 100000, 2), True

    m_usd = USD_YEAR_RE.search(salary_text or "")
    if m_usd:
        num = float(m_usd.group(1).replace(",", ""))
        if m_usd.group(2):
            num *= 1000
        if num >= 5000:
            return round((num * 85) / 100000, 2), is_stipend

    return None, is_stipend


def is_priority_company(job: dict[str, Any], cfg: dict[str, Any]) -> bool:
    blob = f"{job.get('company', '')} {job.get('title', '')}".lower()
    return any(c.lower() in blob for c in cfg.get("priority_companies", []))


def filter_job(job: dict[str, Any], cfg: dict[str, Any]) -> tuple[bool, str, float | None]:
    fcfg = cfg["filters"]
    url = job.get("apply_url", "")
    source = job.get("source", "")
    title = job.get("title", "")
    title_l = title.lower()
    loc_l = (job.get("location") or "").lower()
    desc_l = (job.get("description") or "").lower()

    # 0. Strict platform allowlist
    if not is_platform_allowed(url, source=source, allow_web_fallback=True):
        return False, f"Platform not in allowed 8 list (url={url})", None

    # 1. Track check (must match one of the 6 target tracks & synonyms)
    matched_track = any(
        any(tok in title_l or (source.startswith("Web Search Fallback") and tok in desc_l[:400])
            for tok in prof["target_titles"])
        for prof in cfg["career_profiles"]
    )
    if not matched_track:
        return False, "Does not match any of the 6 target engineering tracks", None

    # 2. Exclude senior / PhD-only roles
    for bad in fcfg.get("exclude_senior_keywords", []):
        if bad in title_l:
            return False, f"Excluded seniority/level keyword in title: '{bad.strip()}'", None

    # 3. Fresher / 0 yrs / Intern / 2027 level check
    has_entry_signal = any(k in f"{title_l} {desc_l[:1000]}" for k in fcfg.get("allowed_levels", []))
    if not has_entry_signal:
        return False, "No intern/fresher/0-yr/2027 entry-level signal found", None

    max_req = int(fcfg.get("max_experience_years_required", 1))
    for m in MIN_YRS_RE.finditer(desc_l[:2500]):
        yrs = int(m.group(1))
        if yrs > max_req and not any(k in title_l for k in ("intern", "2027", "fresher", "interim")):
            return False, f"Requires {yrs}+ years experience (exceeds fresher/0-1 yr filter)", None

    # 4. Location check:
    #    - General companies/startups: strictly Hyderabad/Telangana OR Remote (no relocation)
    #    - Big MNCs / priority companies: anywhere in India allowed (India only; no foreign onsite)
    is_gmail_alert = source.startswith("Gmail Alert")
    is_web_fallback = source.startswith("Web Search Fallback")
    is_mnc = is_priority_company(job, cfg)
    has_hyd = any(k in loc_l for k in ("hyderabad", "telangana", "secunderabad", "hitec city", "hitech city", "gachibowli", "madhapur", "kondapur"))
    has_remote = any(k in loc_l for k in ("remote", "work from home", "wfh", "anywhere", "worldwide", "global"))
    india_markers = (
        "india", "hyderabad", "telangana", "bengaluru", "bangalore", "pune", "chennai",
        "mumbai", "noida", "gurugram", "gurgaon", "delhi", "kolkata", "ahmedabad",
        "kochi", "coimbatore", "thiruvananthapuram", "jaipur", "indore",
    )
    has_india = any(k in f"{loc_l} {url.lower()} {title_l} {desc_l[:600]}" for k in india_markers)
    foreign_markers = (
        "/shanghai/", "/beijing/", "/tokyo/", "/london/", "/munich/", "/cambridge/",
        "/santa clara/", "/san jose/", "/austin/", "/seattle/", "/taiwan/", "/hsinchu/",
        "united states", "usa only", "us only", "uk only", "germany", "berlin", "france",
        "singapore", "japan", "china", "canada", "australia",
    )
    has_foreign = any(m in f"{url.lower()} {loc_l} {title_l}" for m in foreign_markers)

    if is_mnc:
        if has_foreign and not has_india:
            return False, f"Foreign MNC role outside India ('{job.get('location')}')", None
        if not (has_india or has_remote):
            return False, f"MNC role does not confirm India or Remote ('{job.get('location')}')", None
    else:
        if is_web_fallback:
            text_all = f"{url.lower()} {title_l} {desc_l[:600]}"
            if any(m in text_all for m in foreign_markers):
                return False, "Foreign city detected in web-search fallback URL/snippet (no relocation)", None
            if not ("hyderabad" in text_all or "telangana" in text_all or "remote" in text_all):
                return False, "Web-search fallback hit does not confirm Hyderabad or Remote", None

        if not (is_gmail_alert or is_web_fallback or has_hyd or has_remote):
            return False, f"Location '{job.get('location')}' requires relocation (not Hyderabad/Remote)", None

        if fcfg.get("no_relocation", True) and not has_hyd and not has_remote:
            for other_city in fcfg.get("excluded_cities_no_relocation", []):
                if other_city in loc_l:
                    return False, f"Requires relocation to '{other_city.title()}' (no relocation policy)", None

    for excl in fcfg.get("excluded_remote_regions", []):
        if excl in loc_l or excl in desc_l[:800]:
            return False, f"Region-locked remote role ('{excl}')", None

    # 5. Salary check: >= 6 LPA when listed; keep undisclosed salaries & stipends
    salary_lpa, is_stipend = parse_salary_lpa(job.get("salary_text", ""), job.get("description", ""))
    min_lpa = float(fcfg.get("min_salary_lpa", 6.0))
    if salary_lpa is not None and not is_stipend and salary_lpa < min_lpa:
        return False, f"Salary {salary_lpa} LPA below floor ({min_lpa} LPA)", salary_lpa
    if salary_lpa is None and not fcfg.get("keep_undisclosed_salary", True):
        return False, "Salary not disclosed", None

    return True, "PASS", salary_lpa
