-- CareerPilot AI — Supabase PostgreSQL Schema
-- Run this once in Supabase Dashboard -> SQL Editor (or via psql "$DIRECT_URL" -f supabase/schema.sql)

create extension if not exists pgcrypto;

-- 1. Verified candidate profile (single source of truth; never fabricated)
create table if not exists candidate_profile (
  id uuid primary key default gen_random_uuid(),
  full_name text not null,
  github_username text,
  graduation_year integer not null default 2027,
  location text not null default 'Hyderabad, Telangana, India',
  education jsonb not null default '[]'::jsonb,
  verified_skills jsonb not null default '[]'::jsonb,
  achievements jsonb not null default '[]'::jsonb,
  updated_at timestamptz not null default now()
);

-- 2. Verified real projects
create table if not exists projects (
  id uuid primary key default gen_random_uuid(),
  slug text unique not null,
  title text not null,
  repo_url text,
  summary text not null,
  tech_stack text[] not null default '{}',
  highlights text[] not null default '{}',
  primary_profiles text[] not null default '{}',
  verified boolean not null default true,
  updated_at timestamptz not null default now()
);

-- 3. Five exact career profiles
create table if not exists career_profiles (
  id uuid primary key default gen_random_uuid(),
  slug text unique not null,
  name text not null,
  target_titles text[] not null default '{}',
  core_skills text[] not null default '{}',
  preferred_resume_key text not null,
  is_active boolean not null default true,
  updated_at timestamptz not null default now()
);

-- 4. Resume versions (originals untouched + tailored ATS copies)
create table if not exists resume_versions (
  id uuid primary key default gen_random_uuid(),
  version_key text unique not null,
  career_profile_slug text references career_profiles(slug) on delete set null,
  source_job_hash text,
  is_original boolean not null default false,
  storage_bucket text not null default 'careerpilot-resumes',
  tex_path text,
  pdf_path text,
  docx_path text,
  before_ats_estimate numeric(5,2),
  after_ats_estimate numeric(5,2),
  notes text,
  created_at timestamptz not null default now()
);

-- 5. Discovered jobs (deduplicated)
create table if not exists discovered_jobs (
  id uuid primary key default gen_random_uuid(),
  dedup_hash text unique not null,
  source text not null,
  title text not null,
  company text not null,
  location text,
  work_mode text,
  experience_text text,
  salary_text text,
  salary_lpa_min numeric(8,2),
  apply_url text not null,
  description text,
  posted_at text,
  passed_filter boolean not null default true,
  filter_reason text,
  best_profile_slug text references career_profiles(slug) on delete set null,
  best_resume_key text,
  match_score numeric(5,2) default 0,
  matching_skills text[] not null default '{}',
  transferable_skills text[] not null default '{}',
  missing_skills text[] not null default '{}',
  status text not null default 'discovered',
  discovered_at timestamptz not null default now(),
  last_seen_at timestamptz not null default now()
);

create index if not exists idx_discovered_jobs_score on discovered_jobs (match_score desc);
create index if not exists idx_discovered_jobs_status on discovered_jobs (status);

-- 6. Prepared applications (prevents duplicates; never auto-submits on ToS-restricted portals)
create table if not exists applications (
  id uuid primary key default gen_random_uuid(),
  job_dedup_hash text unique not null references discovered_jobs(dedup_hash) on delete cascade,
  career_profile_slug text references career_profiles(slug) on delete set null,
  resume_version_key text references resume_versions(version_key) on delete set null,
  status text not null default 'prepared',
  form_answers jsonb not null default '{}'::jsonb,
  cover_letter text,
  gmail_draft_id text,
  applied_at timestamptz,
  last_email_signal text,
  updated_at timestamptz not null default now()
);

-- 7. Verified recruiter contacts (never guessed)
create table if not exists recruiters (
  id uuid primary key default gen_random_uuid(),
  company text not null,
  contact_name text,
  email text,
  linkedin_url text,
  source text not null,
  verified boolean not null default true,
  last_signal text,
  last_contacted_at timestamptz,
  unique (company, email)
);

-- 8. Private Storage Bucket for resumes (originals + tailored outputs)
insert into storage.buckets (id, name, public)
values ('careerpilot-resumes', 'careerpilot-resumes', false)
on conflict (id) do update set public = false;
