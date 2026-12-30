"""Supabase PostgreSQL & private Storage bucket (`careerpilot-resumes`) persistence layer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.config import EnvSettings


class SupabaseStore:
    def __init__(self, env: EnvSettings, bucket: str = "careerpilot-resumes") -> None:
        self.env = env
        self.bucket = bucket
        self._storage_client = None

    def _get_dsn(self) -> str:
        return self.env.database_url or self.env.direct_url

    def _get_supabase(self):
        if self._storage_client is None and self.env.has_supabase_storage:
            from supabase import create_client
            self._storage_client = create_client(self.env.supabase_url, self.env.supabase_service_role_key)
        return self._storage_client

    def upload_private_file(self, local_path: str | Path, remote_path: str, content_type: str = "application/octet-stream") -> str | None:
        client = self._get_supabase()
        if client is None:
            return None
        path_obj = Path(local_path)
        if not path_obj.exists():
            return None
        data = path_obj.read_bytes()
        # Never overwrite originals; tailored files use upsert=True
        upsert = not remote_path.startswith("originals/")
        try:
            client.storage.from_(self.bucket).upload(
                path=remote_path,
                file=data,
                file_options={"content-type": content_type, "upsert": "true" if upsert else "false"},
            )
            return f"{self.bucket}/{remote_path}"
        except Exception as exc:
            # Original already exists -> keep untouched
            if "already exists" in str(exc).lower() or "duplicate" in str(exc).lower():
                return f"{self.bucket}/{remote_path}"
            print(f"[storage] warning uploading {remote_path}: {exc}")
            return None

    def _connect_pg(self, raw_dsn: str):
        import psycopg

        s = raw_dsn.strip().strip('"').strip("'")
        _, rest = s.split("://", 1)
        creds, hostpart = rest.rsplit("@", 1)
        user, pwd = creds.split(":", 1)
        if "/" in hostpart:
            hostport, path = hostpart.split("/", 1)
            dbname = path.split("?", 1)[0] or "postgres"
        else:
            hostport, dbname = hostpart, "postgres"
        if ":" in hostport:
            host, port_s = hostport.rsplit(":", 1)
            port = int(port_s)
        else:
            host, port = hostport, 5432
        return psycopg.connect(
            host=host, port=port, user=user, password=pwd, dbname=dbname,
            sslmode="require", connect_timeout=10, autocommit=True,
        )

    def sync_all(
        self,
        cfg: dict[str, Any],
        passed_jobs: list[dict[str, Any]],
        applications: list[dict[str, Any]],
        resume_versions: list[dict[str, Any]],
    ) -> dict[str, int]:
        dsn = self._get_dsn()
        if not dsn:
            return {}

        counts = {"projects": 0, "career_profiles": 0, "jobs": 0, "resumes": 0, "applications": 0}
        with self._connect_pg(dsn) as conn:
            with conn.cursor() as cur:
                # Detect existing 37-table CarrerAi schema (public.jobs) so we NEVER clobber it
                cur.execute(
                    "select exists (select 1 from information_schema.tables where table_schema='public' and table_name='jobs')"
                )
                has_legacy_schema = bool(cur.fetchone()[0])

                if has_legacy_schema:
                    for j in passed_jobs:
                        norm_url = j["apply_url"].split("?")[0].strip().lower()
                        cur.execute(
                            """
                            insert into public.jobs (
                              id, dedup_key, source_name, title, company, location,
                              work_arrangement, salary_raw, description,
                              application_url, normalized_url, status, created_at, updated_at
                            )
                            values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'ACTIVE'::jobstatus,now(),now())
                            on conflict (dedup_key) do update set
                              title = excluded.title,
                              location = excluded.location,
                              salary_raw = excluded.salary_raw,
                              last_verified_at = now(),
                              updated_at = now()
                            """,
                            (
                                j["dedup_hash"], j["dedup_hash"], j["source"],
                                j["title"][:250], j["company"][:200], (j.get("location") or "")[:200],
                                (j.get("work_mode") or "")[:100], (j.get("salary_text") or "Not Disclosed")[:100],
                                (j.get("description") or "")[:6000],
                                j["apply_url"], norm_url,
                            ),
                        )
                        counts["jobs"] += 1
                    return counts

                # Fresh schema fallback (supabase/schema.sql)
                cand = cfg["candidate"]
                cur.execute(
                    "select id from candidate_profile where github_username = %s limit 1",
                    (cand.get("github_username"),),
                )
                if cur.fetchone() is None:
                    cur.execute(
                        """
                        insert into candidate_profile (full_name, github_username, graduation_year, location, education, verified_skills, achievements)
                        values (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb)
                        """,
                        (
                            cand["full_name"],
                            cand.get("github_username"),
                            cand.get("graduation_year", 2027),
                            cand.get("location", "Hyderabad, Telangana, India"),
                            json.dumps(cand.get("education", [])),
                            json.dumps(cfg.get("verified_skills", [])),
                            json.dumps(cand.get("achievements", [])),
                        ),
                    )

                # 2. Upsert verified projects
                for p in cfg.get("projects", []):
                    cur.execute(
                        """
                        insert into projects (slug, title, repo_url, summary, tech_stack, highlights, primary_profiles, verified)
                        values (%s, %s, %s, %s, %s, %s, %s, true)
                        on conflict (slug) do update set
                          title = excluded.title,
                          summary = excluded.summary,
                          tech_stack = excluded.tech_stack,
                          highlights = excluded.highlights,
                          primary_profiles = excluded.primary_profiles,
                          updated_at = now()
                        """,
                        (
                            p["slug"], p["title"], p.get("repo_url"), p["summary"],
                            p.get("tech_stack", []), p.get("highlights", []), p.get("primary_profiles", []),
                        ),
                    )
                    counts["projects"] += 1

                # 3. Upsert 5 career profiles
                for prof in cfg.get("career_profiles", []):
                    cur.execute(
                        """
                        insert into career_profiles (slug, name, target_titles, core_skills, preferred_resume_key, is_active)
                        values (%s, %s, %s, %s, %s, true)
                        on conflict (slug) do update set
                          name = excluded.name,
                          target_titles = excluded.target_titles,
                          core_skills = excluded.core_skills,
                          preferred_resume_key = excluded.preferred_resume_key,
                          updated_at = now()
                        """,
                        (
                            prof["slug"], prof["name"], prof.get("target_titles", []),
                            prof.get("core_skills", []), prof["preferred_resume_key"],
                        ),
                    )
                    counts["career_profiles"] += 1

                # 4. Upsert discovered jobs
                for j in passed_jobs:
                    cur.execute(
                        """
                        insert into discovered_jobs (
                          dedup_hash, source, title, company, location, work_mode, salary_text, salary_lpa_min,
                          apply_url, description, posted_at, passed_filter, filter_reason,
                          best_profile_slug, best_resume_key, match_score,
                          matching_skills, transferable_skills, missing_skills, status
                        )
                        values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true,'PASS',%s,%s,%s,%s,%s,%s,%s)
                        on conflict (dedup_hash) do update set
                          match_score = excluded.match_score,
                          best_profile_slug = excluded.best_profile_slug,
                          matching_skills = excluded.matching_skills,
                          transferable_skills = excluded.transferable_skills,
                          missing_skills = excluded.missing_skills,
                          last_seen_at = now()
                        """,
                        (
                            j["dedup_hash"], j["source"], j["title"], j["company"],
                            j.get("location"), j.get("work_mode"), j.get("salary_text"), j.get("salary_lpa_min"),
                            j["apply_url"], j.get("description", "")[:6000], j.get("posted_at"),
                            j.get("best_profile_slug"), j.get("best_resume_key"), j.get("match_score", 0),
                            j.get("matching_skills", []), j.get("transferable_skills", []), j.get("missing_skills", []),
                            j.get("status", "discovered"),
                        ),
                    )
                    counts["jobs"] += 1

                # 5. Upsert resume versions
                for rv in resume_versions:
                    cur.execute(
                        """
                        insert into resume_versions (
                          version_key, career_profile_slug, source_job_hash, is_original,
                          storage_bucket, tex_path, pdf_path, docx_path,
                          before_ats_estimate, after_ats_estimate, notes
                        )
                        values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                        on conflict (version_key) do nothing
                        """,
                        (
                            rv["version_key"], rv.get("career_profile_slug"), rv.get("source_job_hash"),
                            rv.get("is_original", False), self.bucket,
                            rv.get("tex_path"), rv.get("pdf_path"), rv.get("docx_path"),
                            rv.get("before_ats_estimate"), rv.get("after_ats_estimate"), rv.get("notes"),
                        ),
                    )
                    counts["resumes"] += 1

                # 6. Insert prepared applications (deduplicated by job_dedup_hash)
                for app in applications:
                    cur.execute(
                        """
                        insert into applications (
                          job_dedup_hash, career_profile_slug, resume_version_key,
                          status, form_answers, cover_letter, gmail_draft_id
                        )
                        values (%s,%s,%s,%s,%s::jsonb,%s,%s)
                        on conflict (job_dedup_hash) do nothing
                        """,
                        (
                            app["job_dedup_hash"], app.get("career_profile_slug"), app.get("resume_version_key"),
                            app.get("status", "prepared"), json.dumps(app.get("form_answers", {})),
                            app.get("cover_letter", ""), app.get("gmail_draft_id"),
                        ),
                    )
                    counts["applications"] += 1
        return counts
