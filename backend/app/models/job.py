from datetime import datetime
from sqlalchemy import JSON, Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import EligibilityStatus, JobStatus, MatchClassification
from app.models.mixins import UUIDTimestampMixin


class JobSource(Base, UUIDTimestampMixin):
    __tablename__ = "job_sources"
    __table_args__ = (UniqueConstraint("source_type", "identifier", name="uq_job_source_type_ident"),)

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)  # greenhouse | lever | remotive | arbeitnow | manual
    identifier: Mapped[str] = mapped_column(String(200), nullable=False)  # board token or slug
    base_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    config_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(80), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class Job(Base, UUIDTimestampMixin):
    __tablename__ = "jobs"

    dedup_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    external_job_id: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("job_sources.id", ondelete="SET NULL"), nullable=True, index=True)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False, default="manual")
    title: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    company: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    company_website: Mapped[str | None] = mapped_column(String(500), nullable=True)
    location: Mapped[str | None] = mapped_column(String(250), nullable=True, index=True)
    work_arrangement: Mapped[str | None] = mapped_column(String(60), nullable=True)  # remote | hybrid | onsite
    employment_type: Mapped[str | None] = mapped_column(String(80), nullable=True)   # full_time | internship | contract
    salary_raw: Mapped[str | None] = mapped_column(String(160), nullable=True)
    experience_raw: Mapped[str | None] = mapped_column(String(160), nullable=True)
    experience_min_years: Mapped[float | None] = mapped_column(Float, nullable=True)
    experience_max_years: Mapped[float | None] = mapped_column(Float, nullable=True)
    education_requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    graduation_eligibility: Mapped[str | None] = mapped_column(String(200), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    application_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    normalized_url: Mapped[str] = mapped_column(String(1000), nullable=False, index=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    date_posted: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    closing_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus), default=JobStatus.ACTIVE, nullable=False, index=True)

    requirements = relationship("JobRequirement", back_populates="job", cascade="all, delete-orphan")
    match_summary = relationship("JobMatch", back_populates="job", uselist=False, cascade="all, delete-orphan")
    profile_matches = relationship("JobProfileMatch", back_populates="job", cascade="all, delete-orphan")
    resume_matches = relationship("JobResumeMatch", back_populates="job", cascade="all, delete-orphan")


class JobRequirement(Base, UUIDTimestampMixin):
    __tablename__ = "job_requirements"

    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    requirement_type: Mapped[str] = mapped_column(String(40), nullable=False)  # required_skill | preferred_skill | domain | constraint
    value: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(200), nullable=False, index=True)

    job = relationship("Job", back_populates="requirements")


class JobMatch(Base, UUIDTimestampMixin):
    __tablename__ = "job_matches"

    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    classification: Mapped[MatchClassification] = mapped_column(Enum(MatchClassification), nullable=False, index=True)
    eligibility_status: Mapped[EligibilityStatus] = mapped_column(Enum(EligibilityStatus), nullable=False, index=True)
    is_fresher_eligible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_2027_grad_eligible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    best_career_profile_id: Mapped[str | None] = mapped_column(ForeignKey("career_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    best_resume_version_id: Mapped[str | None] = mapped_column(ForeignKey("resume_versions.id", ondelete="SET NULL"), nullable=True, index=True)
    matched_skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    transferable_skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    missing_skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    eligibility_notes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    in_review_queue: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    job = relationship("Job", back_populates="match_summary")
    best_profile = relationship("CareerProfile")
    best_resume_version = relationship("ResumeVersion")


class JobProfileMatch(Base, UUIDTimestampMixin):
    __tablename__ = "job_profile_matches"
    __table_args__ = (UniqueConstraint("job_id", "career_profile_id", name="uq_job_profile_match"),)

    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    career_profile_id: Mapped[str] = mapped_column(ForeignKey("career_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    role_relevance_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    keyword_matches: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)

    job = relationship("Job", back_populates="profile_matches")
    career_profile = relationship("CareerProfile")


class JobResumeMatch(Base, UUIDTimestampMixin):
    __tablename__ = "job_resume_matches"
    __table_args__ = (UniqueConstraint("job_id", "resume_version_id", name="uq_job_resume_match"),)

    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_version_id: Mapped[str] = mapped_column(ForeignKey("resume_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    total_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    skill_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)       # /30
    project_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)     # /20
    experience_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)  # /20
    education_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)   # /10
    role_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)        # /10
    location_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)    # /5
    additional_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)  # /5
    classification: Mapped[MatchClassification] = mapped_column(Enum(MatchClassification), nullable=False)
    matched_skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    transferable_skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    missing_skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    job = relationship("Job", back_populates="resume_matches")
    resume_version = relationship("ResumeVersion")
