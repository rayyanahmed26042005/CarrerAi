from datetime import date, datetime
from sqlalchemy import JSON, Boolean, Date, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import ApprovalStatus, ApprovalType, WorkflowStatus
from app.models.mixins import UUIDTimestampMixin


class WorkflowRun(Base, UUIDTimestampMixin):
    __tablename__ = "workflow_runs"

    workflow_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    trigger_source: Mapped[str] = mapped_column(String(80), nullable=False, default="manual")
    status: Mapped[WorkflowStatus] = mapped_column(Enum(WorkflowStatus), default=WorkflowStatus.PENDING, nullable=False, index=True)
    checkpoint_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    input_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    summary_stats: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    logs = relationship("AgentExecutionLog", back_populates="workflow_run", cascade="all, delete-orphan")


class AgentExecutionLog(Base, UUIDTimestampMixin):
    __tablename__ = "agent_execution_logs"

    workflow_run_id: Mapped[str] = mapped_column(ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="COMPLETED")
    input_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    output_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    workflow_run = relationship("WorkflowRun", back_populates="logs")


class Approval(Base, UUIDTimestampMixin):
    __tablename__ = "approvals"

    approval_type: Mapped[ApprovalType] = mapped_column(Enum(ApprovalType), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[ApprovalStatus] = mapped_column(Enum(ApprovalStatus), default=ApprovalStatus.PENDING, nullable=False, index=True)
    decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationPreference(Base, UUIDTimestampMixin):
    __tablename__ = "notification_preferences"

    channel: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)  # email | telegram
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    min_match_score: Mapped[int] = mapped_column(Integer, default=80, nullable=False)
    notify_events: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    config_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class IntegrationCredentialMetadata(Base, UUIDTimestampMixin):
    __tablename__ = "integration_credentials_metadata"

    provider: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)  # gmail | gsheets | telegram | gemini | supabase
    account_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mode: Mapped[str] = mapped_column(String(60), nullable=False, default="unconfigured")  # oauth2 | plugin_cli | api_key | unconfigured
    scopes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="DISCONNECTED")
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class DailyQuota(Base, UUIDTimestampMixin):
    __tablename__ = "daily_quotas"
    __table_args__ = (UniqueConstraint("quota_date", "quota_type", name="uq_daily_quota_date_type"),)

    quota_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    quota_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    used_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_limit: Mapped[int] = mapped_column(Integer, nullable=False)


class ScheduledJob(Base, UUIDTimestampMixin):
    __tablename__ = "scheduled_jobs"

    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    workflow_type: Mapped[str] = mapped_column(String(100), nullable=False)
    cron_expression: Mapped[str] = mapped_column(String(80), nullable=False)
    interval_minutes: Mapped[int] = mapped_column(Integer, default=360, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
