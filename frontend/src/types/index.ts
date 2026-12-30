export interface QuotaItem {
  quota_type: string;
  used_count: number;
  max_limit: number;
  remaining: number;
}

export interface DashboardOverview {
  jobs_discovered_total: number;
  jobs_discovered_today: number;
  eligible_jobs: number;
  excellent_matches: number;
  strong_matches: number;
  applications_prepared: number;
  applications_submitted: number;
  applications_pending: number;
  recruiters_discovered: number;
  emails_drafted: number;
  emails_sent: number;
  recruiter_responses: number;
  interviews: number;
  rejections: number;
  offers: number;
  follow_ups_due: number;
  pending_approvals: number;
  career_profiles_count: number;
  resumes_count: number;
  resume_versions_count: number;
  automation_paused: boolean;
  quotas: QuotaItem[];
}

export interface CareerProfile {
  id: string;
  name: string;
  slug: string;
  description?: string;
  target_roles: string[];
  keywords: string[];
  priority: number;
  is_active: boolean;
}

export interface MasterSkill {
  id: string;
  name: string;
  category: string;
  proficiency: string;
  source: string;
  verification_status: string;
}

export interface MasterProject {
  id: string;
  title: string;
  tagline?: string;
  description: string;
  bullets: string[];
  tech_stack: string[];
  domains: string[];
  verified_metrics: string[];
  repo_url?: string;
  source: string;
  verification_status: string;
}

export interface ResumeVersion {
  id: string;
  resume_id: string;
  version_number: number;
  label: string;
  summary?: string;
  is_tailored: boolean;
  is_approved: boolean;
  ats_score?: number;
  skills: MasterSkill[];
  projects: MasterProject[];
  created_at: string;
  updated_at: string;
}

export interface ResumeItem {
  id: string;
  name: string;
  description?: string;
  target_role?: string;
  is_original: boolean;
  original_filename?: string;
  original_file_type?: string;
  career_profile_ids: string[];
  latest_version?: ResumeVersion;
  version_count: number;
  matched_jobs_count: number;
  applications_count: number;
  updated_at: string;
}

export interface JobMatch {
  overall_score: number;
  classification: string;
  eligibility_status: string;
  is_fresher_eligible: boolean;
  is_2027_grad_eligible: boolean;
  best_career_profile_id?: string;
  best_career_profile_name?: string;
  best_resume_version_id?: string;
  best_resume_name?: string;
  matched_skills: string[];
  transferable_skills: string[];
  missing_skills: string[];
  eligibility_notes: string[];
  explanation: string;
  in_review_queue: boolean;
}

export interface JobItem {
  id: string;
  title: string;
  company: string;
  location?: string;
  work_arrangement?: string;
  employment_type?: string;
  salary_raw?: string;
  experience_raw?: string;
  source_name: string;
  application_url: string;
  description: string;
  category?: string;
  status: string;
  match_summary?: JobMatch;
}

export interface JobDetail extends JobItem {
  profile_matches: Array<{
    id: string;
    career_profile_id: string;
    career_profile_name?: string;
    score: number;
    keyword_matches: string[];
    explanation?: string;
  }>;
  resume_matches: Array<{
    id: string;
    resume_version_id: string;
    resume_name?: string;
    version_label?: string;
    total_score: number;
    skill_score: number;
    project_score: number;
    experience_score: number;
    education_score: number;
    role_score: number;
    location_score: number;
    additional_score: number;
    matched_skills: string[];
    transferable_skills: string[];
    missing_skills: string[];
    explanation: string;
    is_selected: boolean;
    rank: number;
  }>;
}

export interface ApplicationItem {
  id: string;
  job_id: string;
  job_title?: string;
  company?: string;
  location?: string;
  application_url?: string;
  career_profile_name?: string;
  resume_label?: string;
  status: string;
  prepared_answers: Record<string, string>;
  cover_letter?: string;
  notes?: string;
  applied_at?: string;
  updated_at: string;
}

export interface RecruiterItem {
  id: string;
  full_name: string;
  title?: string;
  company: string;
  email?: string;
  linkedin_url?: string;
  confidence_score: number;
  is_verified: boolean;
  do_not_contact: boolean;
  suppression_reason?: string;
  sources: Array<{ source_url: string; source_type: string; evidence_snippet?: string }>;
}

export interface EmailMessageItem {
  id: string;
  to_email: string;
  subject: string;
  body: string;
  status: string;
  gmail_draft_id?: string;
  created_at: string;
}

export interface WorkflowRunItem {
  id: string;
  workflow_type: string;
  trigger_source: string;
  status: string;
  summary_stats: Record<string, unknown>;
  error_message?: string;
  started_at?: string;
  completed_at?: string;
  created_at: string;
}

export interface ApprovalItem {
  id: string;
  approval_type: string;
  title: string;
  description?: string;
  status: string;
  created_at: string;
}

export interface ScheduledJobItem {
  id: string;
  name: string;
  workflow_type: string;
  cron_expression: string;
  interval_minutes: number;
  is_enabled: boolean;
  last_run_at?: string;
  next_run_at?: string;
  last_status?: string;
}
