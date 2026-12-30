"""Matches and scores every job (0-100) against all 6 career profiles & resume versions.
Includes priority bonus for Edge AI / mobile / silicon leaders (NVIDIA, Qualcomm, Apple, Samsung, etc.).
Reports exact matching skills, transferable skills, and missing skills — never invents skills.
"""

from __future__ import annotations

import re
from typing import Any

from src.filtering import is_priority_company

KNOWN_TECH_TERMS = [
    "Python", "TypeScript", "JavaScript", "Kotlin", "Java", "C", "C++", "Go", "Rust", "SQL",
    "FastAPI", "Django", "Flask", "Node.js", "React", "React Native", "Next.js", "Tailwind",
    "PyTorch", "TensorFlow", "TFLite", "Scikit-Learn", "Pandas", "NumPy", "Hugging Face", "Transformers",
    "LangChain", "LangGraph", "RAG", "LLM", "On-Device LLM", "llama.rn", "vLLM", "ONNX", "CUDA",
    "TensorRT", "KV-Cache", "Quantization", "NPU", "Snapdragon", "MLOps", "LLMOps", "MLflow", "Kubeflow", "Airflow",
    "Qdrant", "Pinecone", "Chroma", "PostgreSQL", "MySQL", "SQLite", "SQLAlchemy",
    "MongoDB", "Redis", "Neo4j", "Kafka", "RabbitMQ", "GraphQL", "gRPC", "REST APIs",
    "Docker", "Kubernetes", "Terraform", "AWS", "GCP", "Azure", "Linux", "Embedded Linux", "RTOS", "BSP",
    "Firmware", "CI/CD", "Git", "Android", "iOS", "Asyncio", "NetworkX", "Time-Series",
    "Isolation Forest", "Random Forest",
]

TRANSFERABLE_MAP = {
    "LangChain": "LangGraph",
    "Pinecone": "Qdrant",
    "Chroma": "Qdrant",
    "MySQL": "PostgreSQL",
    "Django": "FastAPI",
    "Flask": "FastAPI",
    "KV-Cache": "KV-Cache Optimization",
    "Time-Series": "Time-Series Forecasting",
    "LLM": "On-Device LLM",
    "LLMOps": "MLOps",
    "Embedded Linux": "Android",
}


def _has_term(text: str, term: str) -> bool:
    escaped = re.escape(term)
    return bool(re.search(rf"(?<![A-Za-z0-9+]){escaped}(?![A-Za-z0-9+])", text, re.I))


def score_job(job: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    title_l = (job.get("title") or "").lower()
    desc = job.get("description") or ""
    blob = f"{job.get('title', '')} {desc}"

    verified_skills = set(cfg.get("verified_skills", []))
    verified_lower = {s.lower(): s for s in verified_skills}

    jd_terms = [t for t in KNOWN_TECH_TERMS if _has_term(blob, t)]
    matching: list[str] = []
    transferable: list[str] = []
    missing: list[str] = []

    for term in jd_terms:
        if term.lower() in verified_lower:
            matching.append(verified_lower[term.lower()])
        elif term in TRANSFERABLE_MAP and TRANSFERABLE_MAP[term] in verified_skills:
            transferable.append(f"{term} (via {TRANSFERABLE_MAP[term]})")
        else:
            missing.append(term)

    priority = is_priority_company(job, cfg)
    priority_bonus = float(cfg.get("priority_company_bonus", 12.0)) if priority else 0.0

    profile_scores: list[dict[str, Any]] = []
    for prof in cfg["career_profiles"]:
        title_hits = sum(1 for kw in prof["target_titles"] if kw in title_l)
        title_score = min(35.0, title_hits * 18.0) if title_hits else 0.0

        core = prof.get("core_skills", [])
        core_hits = sum(1 for s in core if _has_term(blob, s))
        if jd_terms:
            skill_ratio = (len(matching) + 0.5 * len(transferable)) / max(1, len(jd_terms))
            skill_score = min(40.0, (skill_ratio * 30.0) + min(10.0, core_hits * 3.0))
        else:
            skill_score = min(22.0, core_hits * 4.5)

        bonus = 0.0
        if any(k in title_l for k in ("intern", "2027", "fresher", "new grad", "trainee", "interim")):
            bonus += 10.0
        loc_l = (job.get("location") or "").lower()
        if "hyderabad" in loc_l or "telangana" in loc_l:
            bonus += 6.0
        elif "remote" in loc_l or job.get("work_mode") == "Remote":
            bonus += 5.0

        total = round(min(100.0, title_score + skill_score + bonus + priority_bonus), 1)
        profile_scores.append(
            {
                "profile_slug": prof["slug"],
                "profile_name": prof["name"],
                "resume_key": prof["preferred_resume_key"],
                "score": total,
            }
        )

    profile_scores.sort(key=lambda x: x["score"], reverse=True)
    best = profile_scores[0]
    return {
        "best_profile_slug": best["profile_slug"],
        "best_profile_name": best["profile_name"],
        "best_resume_key": best["resume_key"],
        "match_score": best["score"],
        "is_priority_company": priority,
        "all_profile_scores": profile_scores,
        "matching_skills": sorted(set(matching)),
        "transferable_skills": sorted(set(transferable)),
        "missing_skills": sorted(set(missing)),
    }
