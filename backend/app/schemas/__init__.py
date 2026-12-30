from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    ApplicationStatus,
    ApprovalStatus,
    ApprovalType,
    EligibilityStatus,
    EmailDirection,
    EmailStatus,
    FollowUpStatus,
    JobStatus,
    MatchClassification,
    VerificationStatus,
    WorkflowStatus,
)


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- User & Master Profile ---
class UserRead(ORMBase):
    id: str
    full_name: str
    email: str | None = None
    phone: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None
    degree: str
    college: str
    graduation_year: int
    current_status: str
    experience_level: str
    primary_location: str
    preferred_locations: list[str]
    employment_preferences: list[str]
    technical_interests: list[str]
    automation_paused: bool
    created_at: datetime
    updated_at: datetime


class UserUpdate(BaseModel):
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None
    degree: str | None = None
    college: str | None = None
    graduation_year: int | None = None
    current_status: str | None = None
    experience_level: str | None = None
    primary_location: str | None = None
    preferred_locations: list[str] | None = None
    employment_preferences: list[str] | None = None
    technical_interests: list[str] | None = None
    automation_paused: bool | None = None


class CareerProfileCreate(BaseModel):
    name: str
    slug: str | None = None
    description: str | None = None
    target_roles: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    priority: int = 5
    is_active: bool = True


class CareerProfileUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    target_roles: list[str] | None = None
    keywords: list[str] | None = None
    priority: int | None = None
    is_active: bool | None = None


class CareerProfileRead(ORMBase):
    id: str
    user_id: str
    name: str
    slug: str
    description: str | None = None
    target_roles: list[str]
    keywords: list[str]
    priority: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SkillCreate(BaseModel):
    name: str
    category: str = "Technical"
    proficiency: str = "Intermediate"
    years_experience: float | None = None
    source: str = "User profile"
    verification_status: VerificationStatus = VerificationStatus.SELF_REPORTED


class SkillRead(ORMBase):
    id: str
    name: str
    normalized_name: str
    category: str
    proficiency: str
    years_experience: float | None = None
    source: str
    verification_status: VerificationStatus
    created_at: datetime


class ProjectCreate(BaseModel):
    title: str
    tagline: str | None = None
    description: str
    bullets: list[str] = Field(default_factory=list)
    tech_stack: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    verified_metrics: list[str] = Field(default_factory=list)
    repo_url: str | None = None
    demo_url: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    source: str = "User profile"
    verification_status: VerificationStatus = VerificationStatus.SELF_REPORTED


class ProjectRead(ORMBase):
    id: str
    title: str
    tagline: str | None = None
    description: str
    bullets: list[str]
    tech_stack: list[str]
    domains: list[str]
    verified_metrics: list[str]
    repo_url: str | None = None
    demo_url: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    source: str
    verification_status: VerificationStatus
    created_at: datetime


class ExperienceCreate(BaseModel):
    organization: str
    role_title: str
    experience_type: str = "Internship"
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    bullets: list[str] = Field(default_factory=list)
    verified_metrics: list[str] = Field(default_factory=list)
    source: str = "User profile"
    verification_status: VerificationStatus = VerificationStatus.SELF_REPORTED


class ExperienceRead(ORMBase):
    id: str
    organization: str
    role_title: str
    experience_type: str
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    bullets: list[str]
    verified_metrics: list[str]
    source: str
    verification_status: VerificationStatus


class EducationCreate(BaseModel):
    institution: str
    degree: str
    field_of_study: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    gpa: str | None = None
    coursework: list[str] = Field(default_factory=list)
    source: str = "User profile"
    verification_status: VerificationStatus = VerificationStatus.VERIFIED


class EducationRead(ORMBase):
    id: str
    institution: str
    degree: str
    field_of_study: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    gpa: str | None = None
    coursework: list[str]
    source: str
    verification_status: VerificationStatus


class AchievementCreate(BaseModel):
    title: str
    category: str = "Achievement"
    description: str | None = None
    date_label: str | None = None
    url: str | None = None
    source: str = "User profile"
    verification_status: VerificationStatus = VerificationStatus.SELF_REPORTED


class AchievementRead(ORMBase):
    id: str
    title: str
    category: str
    description: str | None = None
    date_label: str | None = None
    url: str | None = None
    source: str
    verification_status: VerificationStatus


class CertificationCreate(BaseModel):
    name: str
    issuer: str
    issue_date: str | None = None
    credential_url: str | None = None
    source: str = "User profile"
    verification_status: VerificationStatus = VerificationStatus.SELF_REPORTED


class CertificationRead(ORMBase):
    id: str
    name: str
    issuer: str
    issue_date: str | None = None
    credential_url: str | None = None
    source: str
    verification_status: VerificationStatus


# --- Resumes ---
class ResumeCreate(BaseModel):
    name: str
    description: str | None = None
    target_role: str | None = None
    summary: str | None = None
    layout_template: str = "ats_clean"
    skill_ids: list[str] = Field(default_factory=list)
    project_ids: list[str] = Field(default_factory=list)
    career_profile_ids: list[str] = Field(default_factory=list)


class ResumeVersionCreate(BaseModel):
    label: str
    summary: str | None = None
    layout_template: str = "ats_clean"
    skill_ids: list[str] = Field(default_factory=list)
    project_ids: list[str] = Field(default_factory=list)
    is_approved: bool = True


class ResumeVersionRead(ORMBase):
    id: str
    resume_id: str
    version_number: int
    label: str
    summary: str | None = None
    layout_template: str
    pdf_path: str | None = None
    docx_path: str | None = None
    tex_path: str | None = None
    is_tailored: bool
    is_approved: bool
    source_job_id: str | None = None
    ats_score: float | None = None
    created_at: datetime
    updated_at: datetime


class ResumeVersionDetail(ResumeVersionRead):
    skills: list[SkillRead] = Field(default_factory=list)
    projects: list[ProjectRead] = Field(default_factory=list)
    content_json: dict[str, Any] = Field(default_factory=dict)


class ResumeRead(ORMBase):
    id: str
    name: str
    description: str | None = None
    target_role: str | None = None
    is_original: bool
    original_filename: str | None = None
    original_file_type: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    career_profile_ids: list[str] = Field(default_factory=list)
    latest_version: ResumeVersionDetail | None = None
    version_count: int = 0
    matched_jobs_count: int = 0
    applications_count: int = 0


# --- Jobs & Matching ---
class JobSourceCreate(BaseModel):
    name: str
    source_type: str  # greenhouse | lever | remotive | arbeitnow | manual
    identifier: str
    base_url: str | None = None
    is_enabled: bool = True
    config_json: dict[str, Any] = Field(default_factory=dict)


class JobSourceRead(ORMBase):
    id: str
    name: str
    source_type: str
    identifier: str
    base_url: str | None = None
    is_enabled: bool
    last_synced_at: datetime | None = None
    last_status: str | None = None
    last_error: str | None = None


class JobCreate(BaseModel):
    title: str
    company: str
    company_website: str | None = None
    location: str | None = None
    work_arrangement: str | None = None
    employment_type: str | None = None
    salary_raw: str | None = None
    experience_raw: str | None = None
    education_requirements: str | None = None
    graduation_eligibility: str | None = None
    description: str
    application_url: str
    source_name: str = "manual"
    external_job_id: str | None = None
    category: str | None = None


class JobResumeMatchRead(ORMBase):
    id: str
    resume_version_id: str
    resume_name: str | None = None
    version_label: str | None = None
    total_score: float
    skill_score: float
    project_score: float
    experience_score: float
    education_score: float
    role_score: float
    location_score: float
    additional_score: float
    classification: MatchClassification
    matched_skills: list[str]
    transferable_skills: list[str]
    missing_skills: list[str]
    explanation: str
    is_selected: bool
    rank: int


class JobProfileMatchRead(ORMBase):
    id: str
    career_profile_id: str
    career_profile_name: str | None = None
    score: float
    role_relevance_score: float
    keyword_matches: list[str]
    explanation: str | None = None


class JobMatchRead(ORMBase):
    id: str
    overall_score: float
    classification: MatchClassification
    eligibility_status: EligibilityStatus
    is_fresher_eligible: bool
    is_2027_grad_eligible: bool
    best_career_profile_id: str | None = None
    best_career_profile_name: str | None = None
    best_resume_version_id: str | None = None
    best_resume_name: str | None = None
    matched_skills: list[str]
    transferable_skills: list[str]
    missing_skills: list[str]
    eligibility_notes: list[str]
    explanation: str
    in_review_queue: bool


class JobRead(ORMBase):
    id: str
    dedup_key: str
    external_job_id: str | None = None
    source_name: str
    title: str
    company: str
    company_website: str | None = None
    location: str | None = None
    work_arrangement: str | None = None
    employment_type: str | None = None
    salary_raw: str | None = None
    experience_raw: str | None = None
    experience_min_years: float | None = None
    experience_max_years: float | None = None
    education_requirements: str | None = None
    graduation_eligibility: str | None = None
    description: str
    application_url: str
    category: str | None = None
    date_posted: datetime | None = None
    closing_date: datetime | None = None
    last_verified_at: datetime | None = None
    status: JobStatus
    created_at: datetime
    match_summary: JobMatchRead | None = None


class JobDetailRead(JobRead):
    profile_matches: list[JobProfileMatchRead] = Field(default_factory=list)
    resume_matches: list[JobResumeMatchRead] = Field(default_factory=list)


# --- Applications ---
class ApplicationCreate(BaseModel):
    job_id: str
    career_profile_id: str | None = None
    resume_version_id: str | None = None
    notes: str | None = None


class ApplicationUpdate(BaseModel):
    status: ApplicationStatus | None = None
    career_profile_id: str | None = None
    resume_version_id: str | None = None
    prepared_answers: dict[str, Any] | None = None
    cover_letter: str | None = None
    notes: str | None = None
    external_reference: str | None = None


class ApplicationRead(ORMBase):
    id: str
    job_id: str
    job_title: str | None = None
    company: str | None = None
    location: str | None = None
    application_url: str | None = None
    career_profile_id: str | None = None
    career_profile_name: str | None = None
    resume_version_id: str | None = None
    resume_label: str | None = None
    status: ApplicationStatus
    prepared_answers: dict[str, Any]
    cover_letter: str | None = None
    notes: str | None = None
    applied_at: datetime | None = None
    last_status_change_at: datetime | None = None
    external_reference: str | None = None
    created_at: datetime
    updated_at: datetime


# --- Recruiters & Emails ---
class RecruiterCreate(BaseModel):
    full_name: str
    title: str | None = None
    company: str
    email: str | None = None
    linkedin_url: str | None = None
    source_url: str
    source_type: str = "company_page"
    evidence_snippet: str | None = None
    confidence_score: float = 0.7


class RecruiterRead(ORMBase):
    id: str
    full_name: str
    title: str | None = None
    company: str
    email: str | None = None
    linkedin_url: str | None = None
    confidence_score: float
    is_verified: bool
    do_not_contact: bool
    suppression_reason: str | None = None
    last_verified_at: datetime | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)


class EmailDraftRequest(BaseModel):
    recruiter_id: str | None = None
    job_id: str | None = None
    to_email: str
    purpose: str = "recruiter_outreach"  # recruiter_outreach | referral | follow_up
    career_profile_id: str | None = None
    resume_version_id: str | None = None
    custom_note: str | None = None


class EmailMessageRead(ORMBase):
    id: str
    thread_id: str | None = None
    recruiter_id: str | None = None
    job_id: str | None = None
    career_profile_id: str | None = None
    resume_version_id: str | None = None
    gmail_message_id: str | None = None
    gmail_draft_id: str | None = None
    direction: EmailDirection
    to_email: str
    from_email: str | None = None
    subject: str
    body: str
    status: EmailStatus
    sent_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime


class FollowUpRead(ORMBase):
    id: str
    application_id: str | None = None
    recruiter_id: str | None = None
    attempt_number: int
    due_at: datetime
    status: FollowUpStatus
    draft_subject: str | None = None
    draft_body: str | None = None
    stopped_reason: str | None = None


# --- Ops & Orchestration ---
class WorkflowRunRead(ORMBase):
    id: str
    workflow_type: str
    trigger_source: str
    status: WorkflowStatus
    checkpoint_id: str | None = None
    summary_stats: dict[str, Any]
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class AgentLogRead(ORMBase):
    id: str
    workflow_run_id: str
    agent_name: str
    status: str
    input_summary: dict[str, Any]
    output_summary: dict[str, Any]
    duration_ms: int
    retry_count: int
    error_message: str | None = None
    created_at: datetime


class ApprovalRead(ORMBase):
    id: str
    approval_type: ApprovalType
    entity_type: str
    entity_id: str
    title: str
    description: str | None = None
    payload: dict[str, Any]
    status: ApprovalStatus
    decision_notes: str | None = None
    decided_at: datetime | None = None
    created_at: datetime


class ApprovalDecision(BaseModel):
    decision: ApprovalStatus
    notes: str | None = None


class ScheduledJobRead(ORMBase):
    id: str
    name: str
    workflow_type: str
    cron_expression: str
    interval_minutes: int
    is_enabled: bool
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None
    last_status: str | None = None


class DashboardOverview(BaseModel):
    jobs_discovered_total: int
    jobs_discovered_today: int
    eligible_jobs: int
    excellent_matches: int
    strong_matches: int
    applications_prepared: int
    applications_submitted: int
    applications_pending: int
    recruiters_discovered: int
    emails_drafted: int
    emails_sent: int
    recruiter_responses: int
    interviews: int
    rejections: int
    offers: int
    follow_ups_due: int
    pending_approvals: int
    career_profiles_count: int
    resumes_count: int
    resume_versions_count: int
    automation_paused: bool
    quotas: list[dict[str, Any]]
