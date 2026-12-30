import tempfile
import unittest
from pathlib import Path

from src.config import load_profile_config
from src.filtering import filter_job
from src.matcher import score_job
from src.resume_tailor import generate_tailored_resume
from src.sources.public_apis import detect_allowed_platform, fetch_all_public_jobs
from src.sources.web_search import find_missing_priority_companies
from src.taxonomy_expander import suggest_new_titles
from src.telegram_notify import format_telegram_message


class CareerPilotCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = load_profile_config()

    def test_removed_platforms_blocked(self) -> None:
        for flag in ("arbeitnow_enabled", "remotive_enabled", "greenhouse_enabled", "lever_enabled"):
            with self.assertRaises(RuntimeError):
                fetch_all_public_jobs({flag: True})

    def test_only_8_allowed_platforms(self) -> None:
        self.assertEqual(detect_allowed_platform("https://www.naukri.com/job-listings-123"), "naukri")
        self.assertEqual(detect_allowed_platform("https://in.indeed.com/viewjob?jk=abc"), "indeed")
        self.assertEqual(detect_allowed_platform("https://internshala.com/internship/detail/xyz"), "internshala")
        self.assertEqual(detect_allowed_platform("https://www.linkedin.com/jobs/view/123"), "linkedin")
        self.assertEqual(detect_allowed_platform("https://wellfound.com/jobs/999"), "wellfound")
        self.assertEqual(detect_allowed_platform("https://www.glassdoor.co.in/job-listing/a"), "glassdoor")
        self.assertEqual(detect_allowed_platform("https://angel.co/company/foo/jobs/1"), "angel.co")
        self.assertEqual(detect_allowed_platform("https://www.idealist.org/en/internship/1"), "idealist")
        self.assertIsNone(detect_allowed_platform("https://remotive.com/remote-jobs/1"))
        self.assertIsNone(detect_allowed_platform("https://boards.greenhouse.io/stripe/jobs/1"))
        self.assertIsNone(detect_allowed_platform("https://jobs.lever.co/cred/1"))

    def test_strict_hyderabad_no_relocation_and_6_tracks(self) -> None:
        naukri_edge = {
            "source": "Gmail Alert (Naukri)",
            "title": "On-Device AI Inference Engineer Intern (2027)",
            "company": "Qualcomm",
            "location": "Hyderabad, Telangana",
            "work_mode": "Onsite",
            "salary_text": "Not Disclosed",
            "apply_url": "https://www.naukri.com/job-listings-qualcomm-edge-ai",
            "description": "On-Device LLM, Python, Android, C++.",
        }
        embedded_hyd = {
            **naukri_edge,
            "title": "Embedded Software Engineer / BSP Intern",
            "apply_url": "https://in.indeed.com/viewjob?jk=emb1",
        }
        remote_ai = {
            **naukri_edge,
            "title": "Agentic AI Engineer Intern",
            "location": "Remote",
            "apply_url": "https://wellfound.com/jobs/12345",
        }
        bad_platform = {**naukri_edge, "apply_url": "https://remotive.com/remote-jobs/99"}
        bad_relocate = {**naukri_edge, "source": "Web Search Fallback (Tavily)", "location": "Bengaluru, Karnataka", "description": "Bengaluru onsite role"}
        bad_foreign = {**naukri_edge, "source": "Web Search Fallback (Tavily)", "apply_url": "https://careers.arm.com/job/shanghai/edge-ai-intern/1"}
        bad_us_remote = {**naukri_edge, "location": "US-Remote"}
        bad_salary = {**naukri_edge, "title": "FastAPI Backend Developer Fresher", "salary_text": "4.2 LPA"}

        self.assertTrue(filter_job(naukri_edge, self.cfg)[0])
        self.assertTrue(filter_job(embedded_hyd, self.cfg)[0])
        self.assertTrue(filter_job(remote_ai, self.cfg)[0])
        self.assertFalse(filter_job(bad_platform, self.cfg)[0])
        self.assertFalse(filter_job(bad_relocate, self.cfg)[0])
        self.assertFalse(filter_job(bad_foreign, self.cfg)[0])
        self.assertFalse(filter_job(bad_us_remote, self.cfg)[0])
        self.assertFalse(filter_job(bad_salary, self.cfg)[0])

    def test_priority_bonus_fallback_taxonomy_and_telegram(self) -> None:
        job_qc = {
            "dedup_hash": "qc1234567890",
            "source": "Web Search Fallback (Priority Edge AI)",
            "title": "Edge AI Runtime & Firmware Intern (2027)",
            "company": "Qualcomm",
            "location": "Hyderabad, Telangana",
            "work_mode": "Onsite",
            "salary_text": "Not Disclosed",
            "apply_url": "https://careers.qualcomm.com/careers/job/446719785836",
            "description": "Python, On-Device LLM, Android, C++, BSP, TFLite, NPU.",
        }
        job_other = {**job_qc, "company": "StartupXYZ", "source": "Gmail Alert (Naukri)", "apply_url": "https://www.naukri.com/job-listings-xyz"}
        m_qc = score_job(job_qc, self.cfg)
        m_other = score_job(job_other, self.cfg)
        self.assertEqual(len(m_qc["all_profile_scores"]), 6)
        self.assertTrue(m_qc["is_priority_company"])
        self.assertGreater(m_qc["match_score"], m_other["match_score"])

        missing = find_missing_priority_companies([job_qc], ["Qualcomm", "NVIDIA", "Apple"])
        self.assertEqual(missing, ["NVIDIA", "Apple"])

        with tempfile.TemporaryDirectory() as td:
            rv = generate_tailored_resume({**job_qc, **m_qc}, m_qc, self.cfg, Path(td))
            tex = Path(rv["local_tex"]).read_text(encoding="utf-8")
            self.assertNotIn("TFLite", tex)  # Never fabricate missing skills
            self.assertIn("Internal ATS compatibility estimate", rv["notes"])
            sug = suggest_new_titles([{"title": "Edge Inference Optimization Specialist"}], self.cfg, Path(td) / "tax.json")
            self.assertIsInstance(sug, list)

        msg = format_telegram_message([{**job_qc, **m_qc}], 10, 1, {}, [], fallback_companies_searched=["NVIDIA", "Apple"])
        self.assertIn("[PRIORITY]", msg)
        self.assertIn("[WEB FALLBACK]", msg)
        self.assertIn("NVIDIA, Apple", msg)


if __name__ == "__main__":
    unittest.main()
