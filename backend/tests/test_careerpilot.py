import os
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Isolate tests in a fresh temp SQLite database before importing app
_TMP_DIR = tempfile.mkdtemp(prefix="careerpilot_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR, 'test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(Path(_TMP_DIR, "storage"))
os.environ["LLM_PROVIDER"] = "local_rules"

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_and_overview(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    ov = client.get("/api/v1/dashboard/overview")
    assert ov.status_code == 200
    data = ov.json()
    assert data["career_profiles_count"] >= 8
    assert data["jobs_discovered_total"] == 0  # Zero fake jobs seeded!


def test_unlimited_career_profiles_crud(client):
    r = client.post(
        "/api/v1/career-profiles",
        json={
            "name": "Custom Robotics AI",
            "target_roles": ["Robotics AI Engineer", "Edge Perception Engineer"],
            "keywords": ["ros2", "cuda", "edge ai", "c++"],
            "priority": 10,
        },
    )
    assert r.status_code == 201
    pid = r.json()["id"]

    r2 = client.patch(f"/api/v1/career-profiles/{pid}", json={"name": "Robotics & Embodied AI"})
    assert r2.status_code == 200
    assert r2.json()["name"] == "Robotics & Embodied AI"

    r3 = client.delete(f"/api/v1/career-profiles/{pid}")
    assert r3.status_code == 200


def test_master_profile_and_multi_resume_flow(client):
    # Add verified skills
    s_py = client.post("/api/v1/master/skills", json={"name": "Python", "verification_status": "VERIFIED"}).json()
    s_cpp = client.post("/api/v1/master/skills", json={"name": "C++", "verification_status": "VERIFIED"}).json()
    s_onnx = client.post("/api/v1/master/skills", json={"name": "ONNX", "verification_status": "VERIFIED"}).json()
    s_fastapi = client.post("/api/v1/master/skills", json={"name": "FastAPI", "verification_status": "VERIFIED"}).json()

    # Add two distinct projects
    p_edge = client.post(
        "/api/v1/master/projects",
        json={
            "title": "On-Device Quantized Vision Pipeline",
            "description": "Deployed quantized vision model with ONNX Runtime in C++.",
            "tech_stack": ["C++", "ONNX", "Edge AI"],
            "domains": ["Edge AI", "On-Device AI"],
            "verification_status": "VERIFIED",
        },
    ).json()
    p_backend = client.post(
        "/api/v1/master/projects",
        json={
            "title": "Async REST Platform",
            "description": "Built FastAPI + PostgreSQL backend service.",
            "tech_stack": ["Python", "FastAPI", "PostgreSQL"],
            "domains": ["Backend"],
            "verification_status": "VERIFIED",
        },
    ).json()

    # Create TWO independent resumes with different skill/project sets
    r_edge = client.post(
        "/api/v1/resumes",
        json={
            "name": "Edge AI Resume",
            "summary": "Edge AI and C++ focused graduate.",
            "skill_ids": [s_cpp["id"], s_onnx["id"]],
            "project_ids": [p_edge["id"]],
        },
    )
    assert r_edge.status_code == 201

    r_back = client.post(
        "/api/v1/resumes",
        json={
            "name": "Backend Resume",
            "summary": "Python FastAPI backend graduate.",
            "skill_ids": [s_py["id"], s_fastapi["id"]],
            "project_ids": [p_backend["id"]],
        },
    )
    assert r_back.status_code == 201

    # Upload an original resume (LaTeX) preserving immutable file
    tex_bytes = b"\\documentclass{article}\\begin{document}Skills: Python, PyTorch, Android, Kotlin\\end{document}"
    up = client.post(
        "/api/v1/resumes/upload",
        data={"name": "Uploaded Original LaTeX", "target_role": "Android Engineer"},
        files={"file": ("original.tex", tex_bytes, "text/plain")},
    )
    assert up.status_code == 201
    assert up.json()["is_original"] is True


def test_job_matching_dedup_tailoring_and_artifacts(client):
    job_payload = {
        "title": "On-Device Edge AI Engineer (Fresher / 2027 Grad)",
        "company": "TestChip Corp",
        "location": "Hyderabad, India",
        "description": "Looking for B.Tech 2027 graduates with C++, ONNX, TensorRT, and Edge AI skills.",
        "application_url": "https://example.com/jobs/123?utm_source=test",
        "external_job_id": "123",
    }
    j1 = client.post("/api/v1/jobs", json=job_payload)
    assert j1.status_code == 201
    detail = j1.json()
    job_id = detail["id"]

    # Verify deduplication ignores UTM tracking params
    j2 = client.post("/api/v1/jobs", json={**job_payload, "application_url": "https://example.com/jobs/123"})
    assert j2.status_code == 201
    assert j2.json()["id"] == job_id

    # Verify dynamic resume selection ranked Edge AI Resume #1
    assert len(detail["resume_matches"]) >= 2
    best = detail["resume_matches"][0]
    assert best["is_selected"] is True
    assert "Edge AI" in best["resume_name"]
    # Verify TensorRT flagged as transferable (not falsely claimed as matched!)
    assert "TensorRT" in detail["match_summary"]["transferable_skills"]
    assert "TensorRT" not in detail["match_summary"]["matched_skills"]

    # Verify tailoring creates a NEW unapproved version + PDF/DOCX/TeX exports
    tail = client.post(f"/api/v1/resumes/tailor/{job_id}")
    assert tail.status_code == 201
    ver_id = tail.json()["id"]
    assert tail.json()["is_tailored"] is True
    assert tail.json()["is_approved"] is False

    for fmt in ("pdf", "docx", "tex"):
        dl = client.get(f"/api/v1/resumes/versions/{ver_id}/download/{fmt}")
        assert dl.status_code == 200
        assert len(dl.content) > 100

    # Verify application preparation + double-apply prevention
    a1 = client.post("/api/v1/applications/prepare", json={"job_id": job_id})
    assert a1.status_code == 201
    a2 = client.post("/api/v1/applications/prepare", json={"job_id": job_id})
    assert a2.json()["id"] == a1.json()["id"]


def test_recruiter_suppression_and_email_drafts(client):
    rec = client.post(
        "/api/v1/recruiters",
        json={
            "full_name": "Hiring Contact",
            "company": "TestChip Corp",
            "email": "careers@testchip.example",
            "source_url": "https://testchip.example/careers",
        },
    ).json()

    # Draft allowed before suppression
    d1 = client.post("/api/v1/emails/draft", json={"recruiter_id": rec["id"], "to_email": rec["email"]})
    assert d1.status_code == 201
    assert d1.json()["status"] == "APPROVAL_PENDING"

    # Suppress recruiter and confirm new draft is blocked
    client.post(f"/api/v1/recruiters/{rec['id']}/suppress?do_not_contact=true")
    d2 = client.post("/api/v1/emails/draft", json={"recruiter_id": rec["id"], "to_email": rec["email"]})
    assert d2.json()["status"] == "SUPPRESSED"


def test_langgraph_workflow_and_kill_switch(client):
    # Run matching workflow
    run = client.post("/api/v1/workflows/run?workflow_type=job_matching")
    assert run.status_code == 200
    assert run.json()["status"] == "COMPLETED"
    logs = client.get(f"/api/v1/workflows/{run.json()['id']}/logs").json()
    assert len(logs) >= 2

    # Pause kill-switch cancels workflow cleanly
    client.post("/api/v1/user/automation-pause?paused=true")
    run2 = client.post("/api/v1/workflows/run?workflow_type=job_matching")
    assert run2.json()["status"] == "CANCELLED"
    client.post("/api/v1/user/automation-pause?paused=false")


def test_advanced_ats_optimization_pipeline(client):
    # Create a deliberately bare resume lacking C++ and ONNX
    s_py = client.post("/api/v1/master/skills", json={"name": "Python", "verification_status": "VERIFIED"}).json()
    res = client.post(
        "/api/v1/resumes",
        json={
            "name": "Base Bare Resume",
            "summary": "Short.",
            "layout_template": "legacy_two_col",
            "skill_ids": [s_py["id"]],
            "project_ids": [],
        },
    ).json()
    base_ver_id = res["latest_version"]["id"]

    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "On-Device AI Engineer (2027 Grad)",
            "company": "QualcommTest",
            "location": "Hyderabad, India",
            "description": (
                "Responsibilities:\n"
                "- Optimize neural network inference pipelines for mobile hardware.\n"
                "- Collaborate with compiler and runtime engineers.\n\n"
                "Requirements:\n"
                "- Strong C++, Python, and ONNX knowledge.\n"
                "- Experience with CUDA.\n\n"
                "Preferred:\n"
                "- Familiarity with Kubernetes.\n"
            ),
            "application_url": "https://example.com/jobs/ats-1",
            "external_job_id": "ats-1",
        },
    ).json()

    opt = client.post(
        f"/api/v1/resumes/ats-optimize/{job['id']}?base_version_id={base_ver_id}&fetch_web=false"
    )
    assert opt.status_code == 201
    report = opt.json()

    assert "not an employer ats vendor score" in report["compatibility_report"]["disclaimer"].lower()
    before = report["compatibility_report"]["original_estimate"]["total_score"]
    after = report["compatibility_report"]["modified_estimate"]["total_score"]
    assert after > before
    assert "C++" in report["compatibility_report"]["newly_matched_keywords"]
    # CUDA and Kubernetes are not in master profile — must NEVER be fabricated
    assert "CUDA" not in report["comparison_after"]["matched_keywords"]
    assert "Kubernetes" not in report["comparison_after"]["matched_keywords"]
    assert report["is_approved"] is False
    assert report["layout_template"] == "ats_single_column"

    for fmt in ("pdf", "docx", "tex"):
        dl = client.get(report["exports"][fmt])
        assert dl.status_code == 200
        assert len(dl.content) > 100

    hist = client.get("/api/v1/resumes/generation-history")
    assert hist.status_code == 200
    assert any(h["resume_version_id"] == report["tailored_resume_version_id"] for h in hist.json())

    edit = client.patch(
        f"/api/v1/resumes/versions/{report['tailored_resume_version_id']}",
        params={"label": "ATS: QualcommTest (Reviewed)"},
    )
    assert edit.status_code == 200
    assert edit.json()["label"] == "ATS: QualcommTest (Reviewed)"
