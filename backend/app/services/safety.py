from datetime import date, datetime, timezone
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.ops import DailyQuota
from app.models.profile import User


def get_quota_limit(quota_type: str) -> int:
    s = get_settings()
    mapping = {
        "emails_sent": s.daily_email_quota,
        "applications_prepared": s.daily_application_prep_quota,
        "applications_submitted": s.daily_application_submit_quota,
        "resume_generations": s.daily_resume_generation_quota,
        "job_discovery_runs": s.daily_discovery_run_quota,
    }
    return mapping.get(quota_type, 25)


def get_or_create_quota(db: Session, quota_type: str, target_date: date | None = None) -> DailyQuota:
    d = target_date or datetime.now(timezone.utc).date()
    q = (
        db.query(DailyQuota)
        .filter(DailyQuota.quota_date == d, DailyQuota.quota_type == quota_type)
        .first()
    )
    if not q:
        q = DailyQuota(quota_date=d, quota_type=quota_type, used_count=0, max_limit=get_quota_limit(quota_type))
        db.add(q)
        db.commit()
        db.refresh(q)
    return q


def check_quota(db: Session, quota_type: str) -> tuple[bool, DailyQuota]:
    q = get_or_create_quota(db, quota_type)
    return q.used_count < q.max_limit, q


def consume_quota(db: Session, quota_type: str, amount: int = 1) -> tuple[bool, DailyQuota]:
    allowed, q = check_quota(db, quota_type)
    if not allowed or (q.used_count + amount > q.max_limit):
        return False, q
    q.used_count += amount
    db.commit()
    db.refresh(q)
    return True, q


def is_automation_paused(db: Session) -> bool:
    user = db.query(User).first()
    return bool(user.automation_paused) if user else False


def list_today_quotas(db: Session) -> list[dict]:
    types = [
        "job_discovery_runs",
        "resume_generations",
        "applications_prepared",
        "applications_submitted",
        "emails_sent",
    ]
    out = []
    for t in types:
        q = get_or_create_quota(db, t)
        out.append({
            "quota_type": t,
            "used_count": q.used_count,
            "max_limit": q.max_limit,
            "remaining": max(0, q.max_limit - q.used_count),
        })
    return out
