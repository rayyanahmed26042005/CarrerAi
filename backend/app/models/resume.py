from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import SoftDeleteMixin, UUIDTimestampMixin


class Resume(Base, UUIDTimestampMixin, SoftDeleteMixin):
    __tablename__ = "resumes"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_role: Mapped[str | None] = mapped_column(String(160), nullable=True)
    is_original: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    original_file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    original_file_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    original_file_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    versions = relationship("ResumeVersion", back_populates="resume", cascade="all, delete-orphan")
    profile_mappings = relationship("ProfileResumeMapping", back_populates="resume", cascade="all, delete-orphan")


class ResumeVersion(Base, UUIDTimestampMixin, SoftDeleteMixin):
    __tablename__ = "resume_versions"
    __table_args__ = (UniqueConstraint("resume_id", "version_number", name="uq_resume_version_num"),)

    resume_id: Mapped[str] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    label: Mapped[str] = mapped_column(String(160), nullable=False, default="v1")
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    layout_template: Mapped[str] = mapped_column(String(80), nullable=False, default="ats_clean")
    raw_extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    docx_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    tex_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_tailored: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source_job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    parent_version_id: Mapped[str | None] = mapped_column(ForeignKey("resume_versions.id", ondelete="SET NULL"), nullable=True)
    ats_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    resume = relationship("Resume", back_populates="versions")
    skill_links = relationship("ResumeSkill", back_populates="resume_version", cascade="all, delete-orphan")
    project_links = relationship("ResumeProject", back_populates="resume_version", cascade="all, delete-orphan")


class ResumeSkill(Base, UUIDTimestampMixin):
    __tablename__ = "resume_skills"
    __table_args__ = (UniqueConstraint("resume_version_id", "skill_id", name="uq_resume_version_skill"),)

    resume_version_id: Mapped[str] = mapped_column(ForeignKey("resume_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    skill_id: Mapped[str] = mapped_column(ForeignKey("master_skills.id", ondelete="CASCADE"), nullable=False, index=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    emphasis_level: Mapped[str] = mapped_column(String(30), default="standard", nullable=False)

    resume_version = relationship("ResumeVersion", back_populates="skill_links")
    skill = relationship("MasterSkill")


class ResumeProject(Base, UUIDTimestampMixin):
    __tablename__ = "resume_projects"
    __table_args__ = (UniqueConstraint("resume_version_id", "project_id", name="uq_resume_version_project"),)

    resume_version_id: Mapped[str] = mapped_column(ForeignKey("resume_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("master_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    custom_bullets: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    resume_version = relationship("ResumeVersion", back_populates="project_links")
    project = relationship("MasterProject")


class ProfileResumeMapping(Base, UUIDTimestampMixin):
    __tablename__ = "profile_resume_mappings"
    __table_args__ = (UniqueConstraint("career_profile_id", "resume_id", name="uq_profile_resume_mapping"),)

    career_profile_id: Mapped[str] = mapped_column(ForeignKey("career_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id: Mapped[str] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    career_profile = relationship("CareerProfile", back_populates="resume_mappings")
    resume = relationship("Resume", back_populates="profile_mappings")


class ResumeGenerationHistory(Base, UUIDTimestampMixin):
    __tablename__ = "resume_generation_history"

    resume_version_id: Mapped[str] = mapped_column(ForeignKey("resume_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    source_version_id: Mapped[str | None] = mapped_column(ForeignKey("resume_versions.id", ondelete="SET NULL"), nullable=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    llm_provider: Mapped[str] = mapped_column(String(80), nullable=False, default="local_rules")
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    diff_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
