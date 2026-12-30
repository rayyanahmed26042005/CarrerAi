-- CareerPilot AI — Supabase Row Level Security (RLS) & Private Storage Policies
-- Run this script in the Supabase SQL Editor after running Alembic migrations (`alembic upgrade head`).
--
-- Security model:
--   1. The FastAPI backend connects using privileged PostgreSQL / service-role credentials.
--   2. All public tables have RLS ENABLED with NO anonymous access (default-deny for `anon`).
--   3. The resume storage bucket (`careerpilot-resumes`) is PRIVATE. Access occurs strictly
--      through backend-authorized signed URLs or service-role uploads.

-- 1. Enable RLS on all 36 CareerPilot tables
DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY[
        'users', 'career_profiles', 'master_skills', 'master_projects', 'master_experience',
        'master_education', 'master_achievements', 'master_certifications',
        'resumes', 'resume_versions', 'resume_skills', 'resume_projects',
        'profile_resume_mappings', 'resume_generation_history',
        'job_sources', 'jobs', 'job_requirements', 'job_matches',
        'job_profile_matches', 'job_resume_matches',
        'applications', 'application_documents', 'interviews', 'offers',
        'recruiters', 'recruiter_sources', 'email_threads', 'email_messages', 'follow_ups',
        'workflow_runs', 'agent_execution_logs', 'approvals',
        'notification_preferences', 'integration_credentials_metadata',
        'daily_quotas', 'scheduled_jobs'
    ];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = tbl) THEN
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY;', tbl);
        END IF;
    END LOOP;
END $$;

-- 2. Revoke direct anonymous access on public schema tables (backend enforces authorization)
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;

-- 3. Create PRIVATE Supabase Storage bucket for uploaded originals & generated PDF/DOCX/LaTeX
INSERT INTO storage.buckets (id, name, public)
VALUES ('careerpilot-resumes', 'careerpilot-resumes', false)
ON CONFLICT (id) DO UPDATE SET public = false;

-- 4. Storage RLS policy: deny anonymous direct access; allow service_role full backend access
DROP POLICY IF EXISTS "Deny anon access to careerpilot resumes" ON storage.objects;
CREATE POLICY "Deny anon access to careerpilot resumes"
    ON storage.objects
    FOR ALL
    TO anon
    USING (bucket_id <> 'careerpilot-resumes');

DROP POLICY IF EXISTS "Service role manages careerpilot resumes" ON storage.objects;
CREATE POLICY "Service role manages careerpilot resumes"
    ON storage.objects
    FOR ALL
    TO service_role
    USING (bucket_id = 'careerpilot-resumes')
    WITH CHECK (bucket_id = 'careerpilot-resumes');
