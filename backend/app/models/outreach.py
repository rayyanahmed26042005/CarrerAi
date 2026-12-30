from datetime import datetime
from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import EmailDirection, EmailStatus, FollowUpStatus
from app.models.mixins import UUIDTimestampMixin


class Recruiter(Base, UUIDTimestampMixin):
    __tablename__ = "recruiters"
    __table_args__ = (UniqueConstraint("email", "company", name="uq_recruiter_email_company"),)

    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    company: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    do_not_contact: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    suppression_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sources = relationship("RecruiterSource", back_populates="recruiter", cascade="all, delete-orphan")


class RecruiterSource(Base, UUIDTimestampMixin):
    __tablename__ = "recruiter_sources"

    recruiter_id: Mapped[str] = mapped_column(ForeignKey("recruiters.id", ondelete="CASCADE"), nullable=False, index=True)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_type: Mapped[str] = mapped_column(String(80), nullable=False, default="company_page")
    evidence_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    recruiter = relationship("Recruiter", back_populates="sources")


class EmailThread(Base, UUIDTimestampMixin):
    __tablename__ = "email_threads"

    gmail_thread_id: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True, index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    application_id: Mapped[str | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), nullable=True, index=True)
    recruiter_id: Mapped[str | None] = mapped_column(ForeignKey("recruiters.id", ondelete="SET NULL"), nullable=True, index=True)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    has_reply: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(60), nullable=False, default="OPEN")

    messages = relationship("EmailMessage", back_populates="thread", cascade="all, delete-orphan")


class EmailMessage(Base, UUIDTimestampMixin):
    __tablename__ = "email_messages"

    thread_id: Mapped[str | None] = mapped_column(ForeignKey("email_threads.id", ondelete="CASCADE"), nullable=True, index=True)
    recruiter_id: Mapped[str | None] = mapped_column(ForeignKey("recruiters.id", ondelete="SET NULL"), nullable=True, index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    career_profile_id: Mapped[str | None] = mapped_column(ForeignKey("career_profiles.id", ondelete="SET NULL"), nullable=True)
    resume_version_id: Mapped[str | None] = mapped_column(ForeignKey("resume_versions.id", ondelete="SET NULL"), nullable=True)
    gmail_message_id: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True, index=True)
    gmail_draft_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    direction: Mapped[EmailDirection] = mapped_column(Enum(EmailDirection), nullable=False)
    to_email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    from_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[EmailStatus] = mapped_column(Enum(EmailStatus), default=EmailStatus.DRAFT, nullable=False, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    thread = relationship("EmailThread", back_populates="messages")


class FollowUp(Base, UUIDTimestampMixin):
    __tablename__ = "follow_ups"

    application_id: Mapped[str | None] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=True, index=True)
    recruiter_id: Mapped[str | None] = mapped_column(ForeignKey("recruiters.id", ondelete="SET NULL"), nullable=True, index=True)
    email_thread_id: Mapped[str | None] = mapped_column(ForeignKey("email_threads.id", ondelete="SET NULL"), nullable=True)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[FollowUpStatus] = mapped_column(Enum(FollowUpStatus), default=FollowUpStatus.SCHEDULED, nullable=False, index=True)
    draft_subject: Mapped[str | None] = mapped_column(String(300), nullable=True)
    draft_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    stopped_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
