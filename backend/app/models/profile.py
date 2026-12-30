from sqlalchemy import JSON, Boolean, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import VerificationStatus
from app.models.mixins import SoftDeleteMixin, UUIDTimestampMixin


class User(Base, UUIDTimestampMixin):
    __tablename__ = "users"

    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    github_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    portfolio_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    degree: Mapped[str] = mapped_column(String(200), nullable=False, default="B.Tech Information Technology")
    college: Mapped[str] = mapped_column(String(300), nullable=False, default="Keshav Memorial Institute of Technology (KMIT), Hyderabad")
    graduation_year: Mapped[int] = mapped_column(Integer, nullable=False, default=2027)
    current_status: Mapped[str] = mapped_column(String(120), nullable=False, default="Final-year undergraduate")
    experience_level: Mapped[str] = mapped_column(String(80), nullable=False, default="Fresher / Entry-level")
    primary_location: Mapped[str] = mapped_column(String(120), nullable=False, default="Hyderabad, India")
    preferred_locations: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    employment_preferences: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    technical_interests: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    automation_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    career_profiles = relationship("CareerProfile", back_populates="user", cascade="all, delete-orphan")


class CareerProfile(Base, UUIDTimestampMixin, SoftDeleteMixin):
    __tablename__ = "career_profiles"
    __table_args__ = (UniqueConstraint("user_id", "slug", name="uq_career_profile_user_slug"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_roles: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    keywords: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    priority: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user = relationship("User", back_populates="career_profiles")
    resume_mappings = relationship("ProfileResumeMapping", back_populates="career_profile", cascade="all, delete-orphan")


class MasterSkill(Base, UUIDTimestampMixin, SoftDeleteMixin):
    __tablename__ = "master_skills"
    __table_args__ = (UniqueConstraint("user_id", "normalized_name", name="uq_master_skill_user_norm"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="Technical")
    proficiency: Mapped[str] = mapped_column(String(50), nullable=False, default="Intermediate")
    years_experience: Mapped[float | None] = mapped_column(nullable=True)
    source: Mapped[str] = mapped_column(String(200), nullable=False, default="User profile")
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus), default=VerificationStatus.SELF_REPORTED, nullable=False
    )


class MasterProject(Base, UUIDTimestampMixin, SoftDeleteMixin):
    __tablename__ = "master_projects"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    tagline: Mapped[str | None] = mapped_column(String(300), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    bullets: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    tech_stack: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    domains: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    verified_metrics: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    repo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    demo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    start_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source: Mapped[str] = mapped_column(String(200), nullable=False, default="User profile")
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus), default=VerificationStatus.SELF_REPORTED, nullable=False
    )


class MasterExperience(Base, UUIDTimestampMixin, SoftDeleteMixin):
    __tablename__ = "master_experience"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    organization: Mapped[str] = mapped_column(String(200), nullable=False)
    role_title: Mapped[str] = mapped_column(String(200), nullable=False)
    experience_type: Mapped[str] = mapped_column(String(60), nullable=False, default="Internship")
    location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    start_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    bullets: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    verified_metrics: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    source: Mapped[str] = mapped_column(String(200), nullable=False, default="User profile")
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus), default=VerificationStatus.SELF_REPORTED, nullable=False
    )


class MasterEducation(Base, UUIDTimestampMixin, SoftDeleteMixin):
    __tablename__ = "master_education"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    institution: Mapped[str] = mapped_column(String(250), nullable=False)
    degree: Mapped[str] = mapped_column(String(200), nullable=False)
    field_of_study: Mapped[str | None] = mapped_column(String(160), nullable=True)
    start_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gpa: Mapped[str | None] = mapped_column(String(40), nullable=True)
    coursework: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    source: Mapped[str] = mapped_column(String(200), nullable=False, default="User profile")
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus), default=VerificationStatus.VERIFIED, nullable=False
    )


class MasterAchievement(Base, UUIDTimestampMixin, SoftDeleteMixin):
    __tablename__ = "master_achievements"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="Achievement")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    date_label: Mapped[str | None] = mapped_column(String(60), nullable=True)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source: Mapped[str] = mapped_column(String(200), nullable=False, default="User profile")
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus), default=VerificationStatus.SELF_REPORTED, nullable=False
    )


class MasterCertification(Base, UUIDTimestampMixin, SoftDeleteMixin):
    __tablename__ = "master_certifications"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(250), nullable=False)
    issuer: Mapped[str] = mapped_column(String(200), nullable=False)
    issue_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    credential_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source: Mapped[str] = mapped_column(String(200), nullable=False, default="User profile")
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus), default=VerificationStatus.SELF_REPORTED, nullable=False
    )
