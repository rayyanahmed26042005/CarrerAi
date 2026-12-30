from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agents.graph import execute_workflow
from app.config import get_settings
from app.database import check_database_health, get_db
from app.services.supabase_storage import supabase_storage
from app.models.application import Application, Interview, Offer
from app.models.enums import (
    ApplicationStatus,
    ApprovalStatus,
    ApprovalType,
    EligibilityStatus,
    EmailDirection,
    EmailStatus,
    FollowUpStatus,
    MatchClassification,
)
from app.models.job import Job, JobMatch
from app.models.ops import AgentExecutionLog, Approval, ScheduledJob, WorkflowRun
from app.models.outreach import EmailMessage, EmailThread, FollowUp, Recruiter
from app.models.profile import CareerProfile, User
from app.models.resume import Resume, ResumeVersion
from app.schemas import (
    AgentLogRead,
    ApprovalDecision,
    ApprovalRead,
    DashboardOverview,
    ScheduledJobRead,
    WorkflowRunRead,
)
from app.services.gmail_service import gmail_service
from app.services.llm import llm_service
from app.services.safety import is_automation_paused, list_today_quotas
from app.services.sheets_service import sheets_service

router = APIRouter(prefix="/api/v1", tags=["Dashboard, Orchestrator & Ops"])


def _get_user(db: Session) -> User:
    u = db.query(User).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not initialized.")
    return u


@router.get("/dashboard/overview", response_model=DashboardOverview)
def dashboard_overview(db: Session = Depends(get_db)):
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return DashboardOverview(
        jobs_discovered_total=db.query(Job).count(),
        jobs_discovered_today=db.query(Job).filter(Job.created_at >= today_start).count(),
        eligible_jobs=db.query(JobMatch).filter(JobMatch.eligibility_status == EligibilityStatus.ELIGIBLE).count(),
        excellent_matches=db.query(JobMatch).filter(JobMatch.classification == MatchClassification.EXCELLENT).count(),
        strong_matches=db.query(JobMatch).filter(JobMatch.classification == MatchClassification.STRONG).count(),
        applications_prepared=db.query(Application).filter(Application.status.in_([ApplicationStatus.PREPARED, ApplicationStatus.APPROVAL_PENDING])).count(),
        applications_submitted=db.query(Application).filter(Application.status == ApplicationStatus.SUBMITTED).count(),
        applications_pending=db.query(Application).filter(Application.status.in_([ApplicationStatus.APPROVAL_PENDING, ApplicationStatus.SCREENING])).count(),
        recruiters_discovered=db.query(Recruiter).count(),
        emails_drafted=db.query(EmailMessage).filter(EmailMessage.status.in_([EmailStatus.DRAFT, EmailStatus.APPROVAL_PENDING])).count(),
        emails_sent=db.query(EmailMessage).filter(EmailMessage.status == EmailStatus.SENT).count(),
        recruiter_responses=db.query(EmailThread).filter(EmailThread.has_reply.is_(True)).count()
        + db.query(EmailMessage).filter(EmailMessage.direction == EmailDirection.INBOUND).count(),
        interviews=db.query(Interview).count() + db.query(Application).filter(Application.status == ApplicationStatus.INTERVIEW).count(),
        rejections=db.query(Application).filter(Application.status == ApplicationStatus.REJECTED).count(),
        offers=db.query(Offer).count() + db.query(Application).filter(Application.status == ApplicationStatus.OFFER).count(),
        follow_ups_due=db.query(FollowUp).filter(FollowUp.status.in_([FollowUpStatus.SCHEDULED, FollowUpStatus.DRAFT_READY]), FollowUp.due_at <= datetime.now(timezone.utc) + timedelta(days=1)).count(),
        pending_approvals=db.query(Approval).filter(Approval.status == ApprovalStatus.PENDING).count(),
        career_profiles_count=db.query(CareerProfile).filter(CareerProfile.is_deleted.is_(False)).count(),
        resumes_count=db.query(Resume).filter(Resume.is_deleted.is_(False)).count(),
        resume_versions_count=db.query(ResumeVersion).filter(ResumeVersion.is_deleted.is_(False)).count(),
        automation_paused=is_automation_paused(db),
        quotas=list_today_quotas(db),
    )


@router.get("/health/db")
def db_health():
    return check_database_health()


@router.get("/health/storage")
def storage_health():
    return supabase_storage.status()


@router.get("/integrations/status")
def integrations_status():
    s = get_settings()
    return {
        "database": check_database_health(),
        "storage": supabase_storage.status(),
        "llm": llm_service.status(),
        "gmail": gmail_service.status(),
        "google_sheets": sheets_service.status(),
        "telegram": {"configured": bool(s.telegram_bot_key), "chat_id_set": bool(s.telegram_chat_id)},
        "supabase": {"url_set": bool(s.supabase_url), "publishable_key_set": bool(s.supabase_publishable_key), "service_role_key_set": bool(s.supabase_service_role_key)},
    }


@router.post("/integrations/sheets/sync")
def trigger_sheets_sync(db: Session = Depends(get_db)):
    return sheets_service.sync_to_sheets(db)


@router.get("/workflows", response_model=list[WorkflowRunRead])
def list_workflow_runs(db: Session = Depends(get_db)):
    return db.query(WorkflowRun).order_by(WorkflowRun.created_at.desc()).limit(50).all()


@router.post("/workflows/run", response_model=WorkflowRunRead)
def run_workflow(workflow_type: str = "full_pipeline", db: Session = Depends(get_db)):
    u = _get_user(db)
    return execute_workflow(db, u.id, workflow_type=workflow_type, trigger_source="manual_dashboard")


@router.get("/workflows/{run_id}/logs", response_model=list[AgentLogRead])
def list_run_logs(run_id: str, db: Session = Depends(get_db)):
    return db.query(AgentExecutionLog).filter(AgentExecutionLog.workflow_run_id == run_id).order_by(AgentExecutionLog.created_at.asc()).all()


@router.get("/approvals", response_model=list[ApprovalRead])
def list_approvals(status: ApprovalStatus | None = None, db: Session = Depends(get_db)):
    q = db.query(Approval)
    if status:
        q = q.filter(Approval.status == status)
    return q.order_by(Approval.created_at.desc()).all()


@router.post("/approvals/{approval_id}/decide", response_model=ApprovalRead)
def decide_approval(approval_id: str, payload: ApprovalDecision, db: Session = Depends(get_db)):
    ap = db.query(Approval).filter(Approval.id == approval_id).first()
    if not ap:
        raise HTTPException(status_code=404, detail="Approval not found.")
    ap.status = payload.decision
    ap.decision_notes = payload.notes
    ap.decided_at = datetime.now(timezone.utc)

    if ap.approval_type == ApprovalType.APPLICATION_SUBMIT:
        app = db.query(Application).filter(Application.id == ap.entity_id).first()
        if app and payload.decision == ApprovalStatus.APPROVED:
            app.status = ApplicationStatus.PREPARED
    elif ap.approval_type in {ApprovalType.EMAIL_SEND, ApprovalType.FOLLOW_UP_SEND}:
        msg = db.query(EmailMessage).filter(EmailMessage.id == ap.entity_id).first()
        if msg:
            msg.status = EmailStatus.APPROVED if payload.decision == ApprovalStatus.APPROVED else EmailStatus.DRAFT

    db.commit()
    db.refresh(ap)
    return ap


@router.get("/schedules", response_model=list[ScheduledJobRead])
def list_schedules(db: Session = Depends(get_db)):
    return db.query(ScheduledJob).order_by(ScheduledJob.name.asc()).all()


@router.post("/schedules/{schedule_id}/toggle", response_model=ScheduledJobRead)
def toggle_schedule(schedule_id: str, enabled: bool, db: Session = Depends(get_db)):
    sch = db.query(ScheduledJob).filter(ScheduledJob.id == schedule_id).first()
    if not sch:
        raise HTTPException(status_code=404, detail="Scheduled job not found.")
    sch.is_enabled = enabled
    db.commit()
    db.refresh(sch)
    return sch
