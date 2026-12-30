"""Strict relevance filters for Rayyan's job search:
1. Location: Hyderabad / Telangana OR pure Remote (India / Worldwide / Anywhere).
2. Role: Engineering / AI / ML / LLM / Backend / SDE / Infrastructure roles ONLY.
   Blocks sales, HR, recruiter, marketing, influencer, finance, M&A, medical, etc.
"""
import re

BLOCKED_TITLE_TERMS = [
    "sales", "account executive", "business development", "marketing", "influencer",
    "artist manager", "community manager", "recruiter", "talent acquisition", "hr ",
    "human resources", "executive assistant", "m&a", "capital formation", "finance",
    "accounting", "legal", "counsel", "medical", "medizin", "nurse", "arzt",
    "feuerwehr", "fulfillment", "warehouse", "driver", "teamleiter", "partner manager",
    "customer success", "content writer", "copywriter", "social media", "seo ",
    "operations manager", "business operations", "strategy & operations",
    "project manager", "scrum master", "product manager",
]

ALLOWED_ROLE_PATTERNS = [
    r"\bedge\s*ai\b", r"\bon[- ]?device\b", r"\binference\b", r"\bembedded\b",
    r"\bmobile\s*ai\b", r"\bandroid\b", r"\bai\s*runtime\b", r"\bmodel\s*deployment\b",
    r"\bml\s*systems\b", r"\bperformance\s*engineer\b", r"\bacceleration\b",
    r"\bdeep\s*learning\b", r"\bmachine\s*learning\b", r"\bml\s*engineer\b",
    r"\bai\s*engineer\b", r"\bapplied\s*ai\b", r"\bapplied\s*scientist\b",
    r"\bnlp\b", r"\bgenerative\s*ai\b", r"\bgen\s*ai\b", r"\bllm\b", r"\brag\b",
    r"\bagentic\b", r"\bmulti[- ]?agent\b", r"\bcomputer\s*vision\b", r"\bai\s*research\b",
    r"\bbackend\b", r"\bback[- ]?end\b", r"\bpython\b", r"\bfastapi\b", r"\bapi\s*developer\b",
    r"\bdistributed\s*systems\b", r"\bmicroservices\b", r"\bcloud\b", r"\bdatabase\s*engineer\b",
    r"\bintegration\s*engineer\b", r"\bplatform\s*engineer\b", r"\bsoftware\s*development\b",
    r"\bsoftware\s*engineer\b", r"\bsde\b", r"\bgraduate\s*engineer\b", r"\bgraduate\s*software\b",
    r"\bassociate\s*software\b", r"\bproduct\s*engineer\b", r"\bapplication\s*developer\b",
    r"\bfull[- ]?stack\b", r"\bsystems\s*development\b", r"\bnew\s*grad\b",
    r"\bcomputer\s*science\b", r"\bmlops\b", r"\bllmops\b", r"\bdevops\b",
    r"\binfrastructure\s*engineer\b", r"\bci/cd\b", r"\bdeveloper\s*productivity\b",
    r"\bdata\s*engineer\b", r"\bai\s*platform\b", r"\bml\s*infrastructure\b",
    r"\bai\s*infrastructure\b", r"\bc\+\+\b", r"\bjava\s*developer\b", r"\bkotlin\b",
]

BLOCKED_SENIORITY_TERMS = [
    r"\bstaff\b", r"\bprincipal\b", r"\bdirector\b", r"\bhead\s+of\b", r"\bvp\b",
    r"\bvice\s+president\b", r"\bchief\b", r"\blead\s+software\b", r"\barchitect\b",
    r"\bmanager\b", r"\bsenior\b", r"\bsr\.?\b", r"\biii\b",
]


def is_location_allowed(location: str | None, work_arrangement: str | None = None) -> tuple[bool, str]:
    loc = f"{location or ''} {work_arrangement or ''}".lower().strip()
    if not loc:
        return False, "Location unspecified (strict Hyderabad/Telangana or Remote filter)."

    # Explicit Hyderabad / Telangana ALWAYS allowed
    if "hyderabad" in loc or "telangana" in loc or "secunderabad" in loc:
        return True, "Hyderabad / Telangana match."

    # Reject explicit foreign onsite / foreign-only remote
    foreign_markers = [
        "germany", "deutschland", "berlin", "munich", "münchen", "dortmund", "regensburg",
        "mülheim", "bochum", "leverkusen", "karlsruhe", "gilching", "bayern", "hessen",
        "homeoffice", "us only", "usa only", "united states only", "uk only", "eu only",
        "europe only", "canada only", "north america only", "latam only", "emea only",
        "poland", "france", "spain", "netherlands", "australia", "singapore", "japan",
    ]
    if any(m in loc for m in foreign_markers):
        return False, f"Location outside Hyderabad / Remote India: '{location}'."

    if "remote" in loc and any(k in loc for k in ["india", "worldwide", "anywhere", "global", "apac", "remote"]):
        return True, f"Remote match: '{location}'."

    return False, f"Location not Hyderabad/Telangana or Remote: '{location}'."


def is_role_allowed(title: str) -> tuple[bool, str]:
    low = (title or "").lower()
    for bad in BLOCKED_TITLE_TERMS:
        if bad in low:
            return False, f"Blocked non-engineering role term: '{bad.strip()}'."

    for sen in BLOCKED_SENIORITY_TERMS:
        if re.search(sen, low):
            return False, f"Blocked senior/leadership role (fresher/intern only): '{title}'."

    for pat in ALLOWED_ROLE_PATTERNS:
        if re.search(pat, low):
            return True, f"Matches target profile pattern."

    return False, f"Title does not match your 5 engineering career profiles: '{title}'."


def is_salary_allowed(salary_raw: str | None, min_lpa: float = 6.0) -> tuple[bool, str]:
    """Allows undisclosed salaries (common in India) and >= min_lpa; flags explicitly lower full-time CTC."""
    if not salary_raw or not salary_raw.strip():
        return True, "Salary not disclosed."
    low = salary_raw.lower()
    # Skip monthly internship stipends (e.g. "25k/month") from the full-time LPA cutoff
    if any(k in low for k in ["month", "/mo", "stipend"]):
        return True, f"Internship stipend listed: '{salary_raw}'."
    # Check explicit LPA / Lakhs range (e.g., "3-5 LPA", "4.5 LPA")
    m_range = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|l\.p\.a)", low)
    if m_range:
        max_lpa = float(m_range.group(2))
        if max_lpa < min_lpa:
            return False, f"Listed CTC '{salary_raw}' is below minimum {min_lpa} LPA."
        return True, f"Listed CTC '{salary_raw}' meets >= {min_lpa} LPA."
    m_single = re.search(r"(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|l\.p\.a)", low)
    if m_single:
        val = float(m_single.group(1))
        if val < min_lpa:
            return False, f"Listed CTC '{salary_raw}' is below minimum {min_lpa} LPA."
        return True, f"Listed CTC '{salary_raw}' meets >= {min_lpa} LPA."
    return True, f"Salary format not restricted: '{salary_raw}'."
