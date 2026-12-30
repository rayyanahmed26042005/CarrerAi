"""Job Discovery service with real permitted public API adapters (Greenhouse, Lever, Remotive, Arbeitnow)."""
import hashlib
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
import httpx
from sqlalchemy.orm import Session

from app.models.enums import JobStatus
from app.models.job import Job, JobRequirement, JobSource
from app.services.filters import is_location_allowed, is_role_allowed
from app.services.resume_parser import KNOWN_SKILLS


def normalize_url(url: str) -> str:
    parsed = urlparse((url or "").strip())
    query = [(k, v) for k, v in parse_qsl(parsed.query) if not k.lower().startswith(("utm_", "ref", "gh_src"))]
    cleaned = parsed._replace(
        scheme=parsed.scheme.lower() or "https",
        netloc=parsed.netloc.lower(),
        path=parsed.path.rstrip("/"),
        query=urlencode(sorted(query)),
        fragment="",
    )
    return urlunparse(cleaned)


def compute_dedup_key(company: str, external_id: str | None, url: str) -> str:
    norm_company = re.sub(r"[^a-z0-9]", "", (company or "").lower())
    norm_url = normalize_url(url)
    ext = (external_id or "").strip().lower()
    raw = f"{norm_company}|{ext}|{norm_url}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def strip_html(html_text: str) -> str:
    if not html_text:
        return ""
    txt = re.sub(r"<(br|p|li|div|/p|/li|/div)[^>]*>", "\n", html_text, flags=re.IGNORECASE)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"&amp;", "&", txt)
    txt = re.sub(r"&lt;", "<", txt)
    txt = re.sub(r"&gt;", ">", txt)
    txt = re.sub(r"&nbsp;", " ", txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    return txt.strip()


def extract_experience_range(text: str) -> tuple[float | None, float | None, str | None]:
    low = text.lower()
    # e.g., "0-2 years", "3 - 5 yrs"
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)", low)
    if m:
        return float(m.group(1)), float(m.group(2)), m.group(0)
    # e.g., "5+ years"
    m = re.search(r"(\d+(?:\.\d+)?)\s*\+\s*(?:years?|yrs?)", low)
    if m:
        return float(m.group(1)), None, m.group(0)
    if any(k in low for k in ["fresher", "new grad", "graduate engineer", "entry level", "entry-level", "0 year", "intern"]):
        return 0.0, 1.0, "Fresher / 0-1 years"
    return None, None, None


def extract_skills_from_text(text: str) -> list[str]:
    low = (text or "").lower()
    found = []
    for sk in KNOWN_SKILLS:
        pat = r"(?<![a-zA-Z0-9+#])" + re.escape(sk.lower()) + r"(?![a-zA-Z0-9+#])"
        if re.search(pat, low):
            found.append(sk)
    return found


def infer_work_arrangement(location: str | None, text: str) -> str | None:
    comb = f"{location or ''} {text[:500]}".lower()
    if "remote" in comb:
        return "remote"
    if "hybrid" in comb:
        return "hybrid"
    if location:
        return "onsite"
    return None


def infer_employment_type(title: str, raw_type: str | None = None) -> str:
    comb = f"{title} {raw_type or ''}".lower()
    if "intern" in comb:
        return "internship"
    if "contract" in comb or "freelance" in comb:
        return "contract"
    return "full_time"


def upsert_job(db: Session, payload: dict[str, Any], source: JobSource | None = None) -> tuple[Job, bool]:
    app_url = payload.get("application_url") or ""
    company = (payload.get("company") or "Unknown").strip()
    ext_id = payload.get("external_job_id")
    dedup = compute_dedup_key(company, ext_id, app_url)

    existing = db.query(Job).filter(Job.dedup_key == dedup).first()
    if existing:
        existing.last_verified_at = datetime.now(timezone.utc)
        db.commit()
        return existing, False

    desc = strip_html(payload.get("description") or "")
    exp_min, exp_max, exp_raw = extract_experience_range(desc)
    if payload.get("experience_raw"):
        exp_raw = payload["experience_raw"]

    title = (payload.get("title") or "Software Engineer").strip()
    location = payload.get("location")
    job = Job(
        dedup_key=dedup,
        external_job_id=ext_id,
        source_id=source.id if source else None,
        source_name=payload.get("source_name") or (source.source_type if source else "manual"),
        title=title,
        company=company,
        company_website=payload.get("company_website"),
        location=location,
        work_arrangement=payload.get("work_arrangement") or infer_work_arrangement(location, desc),
        employment_type=payload.get("employment_type") or infer_employment_type(title, payload.get("raw_employment_type")),
        salary_raw=payload.get("salary_raw") or None,
        experience_raw=exp_raw,
        experience_min_years=exp_min,
        experience_max_years=exp_max,
        education_requirements=payload.get("education_requirements"),
        graduation_eligibility=payload.get("graduation_eligibility"),
        description=desc or title,
        application_url=app_url,
        normalized_url=normalize_url(app_url),
        category=payload.get("category"),
        date_posted=payload.get("date_posted"),
        closing_date=payload.get("closing_date"),
        last_verified_at=datetime.now(timezone.utc),
        status=JobStatus.ACTIVE,
    )
    db.add(job)
    db.flush()

    for sk in extract_skills_from_text(f"{title}\n{desc}"):
        db.add(
            JobRequirement(
                job_id=job.id,
                requirement_type="required_skill",
                value=sk,
                normalized_value=sk.lower(),
            )
        )

    db.commit()
    db.refresh(job)
    return job, True


def _fetch_greenhouse(source: JobSource, limit: int = 30) -> list[dict[str, Any]]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{source.identifier}/jobs?content=true"
    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        r = client.get(url)
        r.raise_for_status()
        data = r.json()
    items = []
    for j in data.get("jobs", [])[:limit]:
        loc = (j.get("location") or {}).get("name")
        items.append({
            "external_job_id": str(j.get("id")),
            "title": j.get("title", ""),
            "company": source.identifier.replace("-", " ").title(),
            "location": loc,
            "description": j.get("content", ""),
            "application_url": j.get("absolute_url", ""),
            "source_name": f"greenhouse:{source.identifier}",
            "date_posted": _parse_dt(j.get("updated_at")),
        })
    return items


def _fetch_lever(source: JobSource, limit: int = 30) -> list[dict[str, Any]]:
    url = f"https://api.lever.co/v0/postings/{source.identifier}?mode=json"
    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        r = client.get(url)
        r.raise_for_status()
        data = r.json()
    items = []
    for j in (data if isinstance(data, list) else [])[:limit]:
        cats = j.get("categories") or {}
        items.append({
            "external_job_id": str(j.get("id")),
            "title": j.get("text", ""),
            "company": source.identifier.replace("-", " ").title(),
            "location": cats.get("location"),
            "raw_employment_type": cats.get("commitment"),
            "category": cats.get("team"),
            "description": j.get("descriptionPlain") or j.get("description") or "",
            "application_url": j.get("hostedUrl", ""),
            "source_name": f"lever:{source.identifier}",
        })
    return items


def _fetch_remotive(source: JobSource, limit: int = 25) -> list[dict[str, Any]]:
    cat = source.identifier or "software-dev"
    url = f"https://remotive.com/api/remote-jobs?category={cat}"
    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        r = client.get(url)
        r.raise_for_status()
        data = r.json()
    items = []
    for j in data.get("jobs", [])[:limit]:
        items.append({
            "external_job_id": str(j.get("id")),
            "title": j.get("title", ""),
            "company": j.get("company_name", "Unknown"),
            "location": j.get("candidate_required_location") or "Remote",
            "work_arrangement": "remote",
            "salary_raw": j.get("salary") or None,
            "raw_employment_type": j.get("job_type"),
            "category": j.get("category"),
            "description": j.get("description", ""),
            "application_url": j.get("url", ""),
            "source_name": "remotive",
            "date_posted": _parse_dt(j.get("publication_date")),
        })
    return items


def _fetch_arbeitnow(source: JobSource, limit: int = 25) -> list[dict[str, Any]]:
    url = "https://www.arbeitnow.com/api/job-board-api"
    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        r = client.get(url)
        r.raise_for_status()
        data = r.json()
    items = []
    for j in data.get("data", [])[:limit]:
        items.append({
            "external_job_id": str(j.get("slug")),
            "title": j.get("title", ""),
            "company": j.get("company_name", "Unknown"),
            "location": j.get("location") or ("Remote" if j.get("remote") else None),
            "work_arrangement": "remote" if j.get("remote") else None,
            "category": ", ".join(j.get("tags", [])[:3]) or None,
            "description": j.get("description", ""),
            "application_url": j.get("url", ""),
            "source_name": "arbeitnow",
        })
    return items


def _parse_dt(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except Exception:
        return None


def sync_job_source(db: Session, source: JobSource, limit: int = 25) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    fetched = 0
    inserted = 0
    duplicates = 0
    try:
        if source.source_type == "greenhouse":
            raw_jobs = _fetch_greenhouse(source, limit=limit)
        elif source.source_type == "lever":
            raw_jobs = _fetch_lever(source, limit=limit)
        elif source.source_type == "remotive":
            raw_jobs = _fetch_remotive(source, limit=limit)
        elif source.source_type == "arbeitnow":
            raw_jobs = _fetch_arbeitnow(source, limit=limit)
        else:
            return {"source": source.name, "status": "SKIPPED", "fetched": 0, "inserted": 0, "duplicates": 0}

        fetched = len(raw_jobs)
        skipped_filter = 0
        for item in raw_jobs:
            if not item.get("application_url"):
                continue
            # Strictly filter BEFORE inserting so junk non-tech or non-Hyderabad/non-Remote roles never pollute DB/Sheets
            role_ok, _ = is_role_allowed(item.get("title", ""))
            loc_ok, _ = is_location_allowed(item.get("location"), item.get("work_arrangement"))
            if not (role_ok and loc_ok):
                skipped_filter += 1
                continue
            _, created = upsert_job(db, item, source=source)
            if created:
                inserted += 1
            else:
                duplicates += 1

        source.last_synced_at = now
        source.last_status = "OK"
        source.last_error = None
        db.commit()
        return {"source": source.name, "status": "OK", "fetched": fetched, "inserted": inserted, "duplicates": duplicates, "skipped_filter": skipped_filter}
    except Exception as exc:
        source.last_synced_at = now
        source.last_status = "ERROR"
        source.last_error = str(exc)[:500]
        db.commit()
        return {"source": source.name, "status": "ERROR", "error": str(exc), "fetched": fetched, "inserted": inserted}


def discover_all_enabled_sources(db: Session, limit_per_source: int = 20) -> dict[str, Any]:
    sources = db.query(JobSource).filter(JobSource.is_enabled.is_(True)).all()
    results = []
    total_inserted = 0
    total_fetched = 0
    for src in sources:
        res = sync_job_source(db, src, limit=limit_per_source)
        results.append(res)
        total_inserted += res.get("inserted", 0)
        total_fetched += res.get("fetched", 0)
    return {
        "sources_checked": len(sources),
        "total_fetched": total_fetched,
        "total_inserted": total_inserted,
        "results": results,
    }
