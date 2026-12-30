"""Ingests Rayyan's REAL original LaTeX resumes (EdgeProfile.tex & Ai_and_backend.tex)
into Supabase PostgreSQL and private Supabase Storage (`careerpilot-resumes`).
Strictly zero fabricated skills, metrics, projects, or experience.
"""
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import SessionLocal
from app.models.enums import VerificationStatus
from app.models.profile import (
    CareerProfile,
    MasterAchievement,
    MasterEducation,
    MasterExperience,
    MasterProject,
    MasterSkill,
    User,
)
from app.models.resume import (
    ProfileResumeMapping,
    Resume,
    ResumeProject,
    ResumeSkill,
    ResumeVersion,
)
from app.services.resume_parser import save_original_file
from app.services.supabase_storage import supabase_storage

RESUMES_DIR = ROOT.parent / "Resumes"

EXACT_PROFILES = [
    {
        "name": "Edge AI / On-Device AI / LLM Inference",
        "slug": "edge-ai-on-device",
        "description": "On-device LLM inference, GGUF quantization, KV-cache reuse, Android NDK/JNI, and ML runtime optimization.",
        "target_roles": [
            "Edge AI Engineer Intern", "AI Inference Engineer Intern", "On-Device AI Engineer",
            "Embedded AI Software Engineer", "Edge ML Engineer", "Mobile AI Engineer",
            "AI Runtime Engineer", "LLM Inference Optimization Engineer", "Model Deployment Engineer",
            "ML Systems Engineer", "AI Performance Engineer", "Generative AI on Edge Engineer",
            "Android AI Engineer", "AI Acceleration Software Engineer", "Deep Learning Runtime Engineer",
        ],
        "keywords": ["edge ai", "on-device", "inference", "llama.cpp", "gguf", "quantization", "kv-cache", "android ndk", "jni", "c++", "cmake", "mobile ai", "npu", "runtime", "embedded ai"],
        "priority": 10,
    },
    {
        "name": "AI / ML Engineering",
        "slug": "ai-ml-engineering",
        "description": "Applied AI/ML, LLMs, RAG pipelines, NLP, multi-agent systems, and deep learning.",
        "target_roles": [
            "AI Engineer Intern", "Machine Learning Engineer Intern", "Applied AI Engineer",
            "Applied Scientist Intern", "NLP Engineer", "Generative AI Engineer",
            "LLM Engineer", "AI Research Engineer Intern", "Deep Learning Engineer",
            "Computer Vision Engineer", "RAG Engineer", "Agentic AI Engineer",
            "Multi-Agent Systems Engineer",
        ],
        "keywords": ["ai engineer", "machine learning", "ml", "llm", "generative ai", "rag", "langgraph", "langchain", "nlp", "transformers", "agentic", "multi-agent", "xgboost", "distilbert", "qdrant", "python"],
        "priority": 10,
    },
    {
        "name": "Backend Engineering",
        "slug": "backend-engineering",
        "description": "Python/FastAPI, Node.js/Express, REST APIs, distributed systems, MongoDB, Redis, MySQL, Qdrant.",
        "target_roles": [
            "Backend Engineer Intern", "Software Engineer Backend", "Python Backend Developer",
            "API Developer", "FastAPI Developer", "Platform Engineer Intern",
            "Distributed Systems Engineer Intern", "Microservices Engineer",
            "Cloud Backend Engineer", "Database Engineer Intern", "Integration Engineer",
        ],
        "keywords": ["backend", "fastapi", "python", "node.js", "express", "rest api", "mongodb", "redis", "mysql", "sqlite", "qdrant", "microservices", "distributed", "jwt", "api"],
        "priority": 9,
    },
    {
        "name": "Software Development / SDE",
        "slug": "software-development-sde",
        "description": "Fresher SDE, Graduate/Associate Software Engineer, Product & Full Stack Engineer roles.",
        "target_roles": [
            "Software Development Engineer Intern", "Software Engineer Intern",
            "Graduate Software Engineer", "Associate Software Engineer",
            "Product Engineer Intern", "Application Developer",
            "Full Stack Developer Intern", "Full Stack Engineer", "Full Stack Software Engineer",
            "Systems Development Engineer",
            "Computer Science Intern", "New Grad Software Engineer",
        ],
        "keywords": ["software engineer", "sde", "graduate", "associate", "new grad", "intern", "fresher", "java", "c++", "python", "javascript", "sql", "data structures", "algorithms", "oop"],
        "priority": 9,
    },
    {
        "name": "AI Infrastructure / LLMOps / DevOps",
        "slug": "ai-infra-llmops",
        "description": "AI/ML infrastructure, model serving, MLOps, LLMOps, CI/CD, and platform engineering.",
        "target_roles": [
            "AI Infrastructure Engineer Intern", "ML Infrastructure Engineer",
            "MLOps Engineer Intern", "LLMOps Engineer", "Cloud Engineer Intern",
            "DevOps Engineer Intern", "Infrastructure Software Engineer",
            "Developer Productivity Engineer", "CI/CD Engineer", "Platform Infrastructure Engineer",
        ],
        "keywords": ["ai infrastructure", "ml infrastructure", "mlops", "llmops", "devops", "cloud", "ci/cd", "platform", "docker", "kubernetes", "serving", "inference", "redis", "mongodb"],
        "priority": 8,
    },
]

VERIFIED_SKILLS = [
    # Languages
    ("C++", "Languages", "EdgeProfile.tex"),
    ("Java", "Languages", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("Kotlin", "Languages", "EdgeProfile.tex"),
    ("Python", "Languages", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("JavaScript", "Languages", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("SQL", "Languages", "EdgeProfile.tex, Ai_and_backend.tex"),
    # Edge AI & Mobile
    ("llama.cpp", "Edge AI & Mobile", "EdgeProfile.tex"),
    ("GGUF Quantization", "Edge AI & Mobile", "EdgeProfile.tex"),
    ("On-device Inference", "Edge AI & Mobile", "EdgeProfile.tex"),
    ("KV-Cache Reuse", "Edge AI & Mobile", "EdgeProfile.tex"),
    ("Android NDK", "Edge AI & Mobile", "EdgeProfile.tex"),
    ("JNI", "Edge AI & Mobile", "EdgeProfile.tex"),
    ("CMake", "Edge AI & Mobile", "EdgeProfile.tex"),
    ("Ninja", "Edge AI & Mobile", "EdgeProfile.tex"),
    ("Android", "Edge AI & Mobile", "EdgeProfile.tex"),
    ("React Native", "Mobile", "EdgeProfile.tex, Ai_and_backend.tex"),
    # AI / ML & Agentic
    ("LLMs", "AI / ML", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("Transformers", "AI / ML", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("NLP", "AI / ML", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("RAG Pipelines", "AI / ML", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("LangGraph", "Agentic Frameworks", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("LangChain", "Agentic Frameworks", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("Multi-Agent Systems", "Agentic Frameworks", "Ai_and_backend.tex"),
    ("ReAct Pattern", "Agentic Frameworks", "Ai_and_backend.tex"),
    ("Prompt Engineering", "AI / ML", "Ai_and_backend.tex"),
    ("Isolation Forest", "AI / ML", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("XGBoost", "AI / ML", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("DistilBERT", "AI / ML", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("MiniLM Embeddings", "AI / ML", "EdgeProfile.tex"),
    # Backend & Databases
    ("FastAPI", "Backend & APIs", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("Node.js", "Backend & APIs", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("Express.js", "Backend & APIs", "Ai_and_backend.tex"),
    ("REST APIs", "Backend & APIs", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("JWT Authentication", "Backend & APIs", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("Pydantic", "Backend & APIs", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("SQLite", "Databases", "EdgeProfile.tex"),
    ("MySQL", "Databases", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("MongoDB", "Databases", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("Redis", "Databases", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("Qdrant", "Databases", "EdgeProfile.tex, Ai_and_backend.tex"),
    # Core CS
    ("Data Structures & Algorithms", "Core CS", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("OOP", "Core CS", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("Operating Systems", "Core CS", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("Computer Networks", "Core CS", "EdgeProfile.tex, Ai_and_backend.tex"),
    ("DBMS", "Core CS", "EdgeProfile.tex, Ai_and_backend.tex"),
]

VERIFIED_PROJECTS = [
    {
        "title": "Porting Large Language Models to Mobile Devices",
        "tagline": "Offline quantized GGUF LLMs on Android via llama.cpp, NDK & JNI",
        "description": "Deployed quantized GGUF LLMs (Q4_K_M, Q5_K_M, Q8_0) on 4-6 GB RAM Android phones running fully offline with an offline RAG pipeline and Kotlin natural-language command modules.",
        "bullets": [
            "Deployed quantized GGUF LLMs (Q4_K_M, Q5_K_M, Q8_0) on 4-6 GB RAM Android phones, running fully offline.",
            "Compiled llama.cpp into a native Android shared library with the NDK, CMake and Ninja, enabling on-device CPU inference.",
            "Built a JNI bridge between the C++ runtime and Kotlin for model loading, tokenization, prompt formatting and sampling on a background thread.",
            "Implemented an offline RAG pipeline using MiniLM embeddings and SQLite for retrieval over local documents.",
            "Created Kotlin native modules mapping natural language commands to Android APIs.",
        ],
        "tech_stack": ["C++", "Kotlin", "Android NDK", "JNI", "CMake", "Ninja", "llama.cpp", "GGUF Quantization", "SQLite", "MiniLM Embeddings"],
        "domains": ["Edge AI", "On-Device AI", "Mobile AI", "Android", "LLM Inference"],
        "verified_metrics": ["Runs fully offline on 4-6 GB RAM Android phones"],
        "start_date": "Feb 2025",
        "end_date": "Aug 2025",
        "source": "EdgeProfile.tex",
    },
    {
        "title": "FIGMENT Shield",
        "tagline": "Real-time AI UPI fraud detection system with sub-100ms inference",
        "description": "Architected a real-time UPI fraud detection system combining 4 AI agents, Isolation Forest, XGBoost, DistilBERT, and graph-based reputation on 21 behavioral features.",
        "bullets": [
            "Architected a real-time UPI fraud detection system with sub-100ms inference, screening QR scans, payment links and transfers before authorization.",
            "Combined 4 AI agents, Isolation Forest, XGBoost, DistilBERT and graph-based reputation on 21 behavioral features to issue ALLOW/CHALLENGE/BLOCK decisions, reducing false positives by 35%.",
            "Developed an end-to-end scalable fintech pipeline using React Native, FastAPI, MongoDB, and Redis.",
        ],
        "tech_stack": ["React Native", "FastAPI", "MongoDB", "Redis", "Isolation Forest", "XGBoost", "DistilBERT", "Multi-Agent Systems"],
        "domains": ["AI/ML", "Backend", "Fintech", "Multi-Agent Systems"],
        "verified_metrics": ["Sub-100ms inference", "35% reduction in false positives", "21 behavioral features"],
        "start_date": "Aug 2026",
        "end_date": "Aug 2026",
        "source": "EdgeProfile.tex, Ai_and_backend.tex",
    },
    {
        "title": "Adaptive RAG System",
        "tagline": "7-node LangGraph state machine with 3-way routing & Qdrant vector index",
        "description": "Designed a 7-node LangGraph state machine with cyclic retrieve-grade-rewrite loop, ReAct agent, Qdrant vector index, async FastAPI backend, MongoDB Atlas, JWT auth, and 3 Pydantic schemas.",
        "bullets": [
            "Designed a 7-node LangGraph state machine with 3-way adaptive routing achieving 91.4% Answer Faithfulness via a retrieve-grade-rewrite loop.",
            "Integrated a ReAct agent (2-iteration cap) with a Qdrant vector index (1000-character chunks, 150-character overlap) for multi-hop reasoning over PDFs.",
            "Structured LLM outputs using 3 Pydantic schemas (RouteIdentifier, Grade, VerificationResult) with crash-safe fallbacks, async FastAPI, MongoDB Atlas, and JWT authentication.",
        ],
        "tech_stack": ["Python", "FastAPI", "LangGraph", "Qdrant", "MongoDB", "JWT Authentication", "Pydantic", "ReAct Pattern"],
        "domains": ["Generative AI", "RAG", "Agentic AI", "Backend"],
        "verified_metrics": ["91.4% Answer Faithfulness", "7-node LangGraph state machine"],
        "start_date": "Mar 2026",
        "end_date": "Apr 2026",
        "source": "EdgeProfile.tex, Ai_and_backend.tex",
    },
    {
        "title": "AI Powered Supply Chain Orchestration",
        "tagline": "Stateful multi-agent LangGraph workflow with RAG knowledge pipeline",
        "description": "Coordinated Demand, Inventory, Supplier, and Coordinator AI agents using LangGraph and a RAG vector database pipeline over PDF, TXT, and CSV documents.",
        "bullets": [
            "Designed and implemented a stateful LangGraph workflow coordinating Demand, Inventory, Supplier, and Coordinator AI agents with RAG-based knowledge.",
            "Developed a RAG pipeline utilizing a vector database to ingest PDF, TXT, and CSV documents dynamically into agent decision prompts.",
        ],
        "tech_stack": ["Python", "FastAPI", "LangGraph", "RAG Pipelines"],
        "domains": ["Agentic AI", "Generative AI", "Backend"],
        "verified_metrics": [],
        "start_date": "Aug 2025",
        "end_date": "Nov 2025",
        "source": "Ai_and_backend.tex",
    },
]


def main() -> None:
    db = SessionLocal()
    try:
        user = db.query(User).first()
        if not user:
            raise RuntimeError("User not found; run seed first.")

        # Update verified contact details & strict location preference (Hyderabad or Remote ONLY)
        user.full_name = "Rayyan Mujtaba Musab"
        user.email = "ahmedrayyan728@gmail.com"
        user.phone = "+91-6304879545"
        user.linkedin_url = "https://www.linkedin.com/in/rayyan-mujtaba-musab-2941833b3/"
        user.github_url = "https://github.com/rayyanahmed26042005"
        user.primary_location = "Hyderabad, India"
        user.preferred_locations = ["Hyderabad, India", "Remote"]
        user.experience_level = "Fresher / 0 years (Intern or Full-Time)"
        db.commit()

        # Replace default profiles cleanly with user's exact 5 profiles (deactivate old unused ones)
        profile_map = {}
        active_slugs = {p["slug"] for p in EXACT_PROFILES}
        for existing in db.query(CareerProfile).filter(CareerProfile.user_id == user.id).all():
            if existing.slug not in active_slugs:
                existing.is_active = False
        for pdata in EXACT_PROFILES:
            prof = db.query(CareerProfile).filter(CareerProfile.user_id == user.id, CareerProfile.slug == pdata["slug"]).first()
            if prof:
                prof.name = pdata["name"]
                prof.description = pdata["description"]
                prof.target_roles = pdata["target_roles"]
                prof.keywords = pdata["keywords"]
                prof.priority = pdata["priority"]
                prof.is_active = True
                prof.is_deleted = False
            else:
                prof = CareerProfile(user_id=user.id, **pdata)
                db.add(prof)
                db.flush()
            profile_map[pdata["slug"]] = prof

        # Education (idempotent)
        if not db.query(MasterEducation).filter(MasterEducation.user_id == user.id, MasterEducation.institution.ilike("%KMIT%")).first():
            db.add(MasterEducation(
                user_id=user.id, institution="Keshav Memorial Institute of Technology (KMIT), Hyderabad",
                degree="B.Tech", field_of_study="Information Technology", start_year=2023, end_year=2027,
                gpa="8.04", source="EdgeProfile.tex, Ai_and_backend.tex", verification_status=VerificationStatus.VERIFIED,
            ))
        else:
            kmit = db.query(MasterEducation).filter(MasterEducation.user_id == user.id, MasterEducation.institution.ilike("%KMIT%")).first()
            kmit.gpa = "8.04"

        if not db.query(MasterEducation).filter(MasterEducation.user_id == user.id, MasterEducation.institution.ilike("%MS Junior%")).first():
            db.add(MasterEducation(
                user_id=user.id, institution="MS Junior College, Hyderabad",
                degree="Intermediate (MPC)", start_year=2021, end_year=2023,
                gpa="97.3%", source="EdgeProfile.tex, Ai_and_backend.tex", verification_status=VerificationStatus.VERIFIED,
            ))

        # Research Experience: HACER-RAG
        if not db.query(MasterExperience).filter(MasterExperience.user_id == user.id, MasterExperience.organization == "HACER-RAG").first():
            db.add(MasterExperience(
                user_id=user.id,
                organization="HACER-RAG",
                role_title="Research: On-Device KV-Cache Reuse for Mobile RAG",
                experience_type="Research",
                start_date="Nov 2026",
                end_date="Nov 2026",
                bullets=[
                    "Designed a KV-cache reuse method for memory-constrained mobile RAG, speeding up offline document queries while preventing outdated answers.",
                    "Applied SHA-256 chunk hashing and fixed chunk ordering to recompute only changed content instead of the whole prompt.",
                    "Benchmarked Gemma 2 2B over 180 runs on a 4 GB RAM Snapdragon 4 Gen 2 Android phone, cutting prefill time by 86.4% (54.9 s to 7.5 s) and speeding up total response 3.65x.",
                ],
                verified_metrics=["86.4% prefill reduction (54.9s to 7.5s)", "3.65x total speedup", "180 runs on Snapdragon 4 Gen 2 (4GB RAM)"],
                source="EdgeProfile.tex",
                verification_status=VerificationStatus.VERIFIED,
            ))

        # Achievement: HackWave Hackathon Winner
        if not db.query(MasterAchievement).filter(MasterAchievement.user_id == user.id, MasterAchievement.title.ilike("%HackWave%")).first():
            db.add(MasterAchievement(
                user_id=user.id,
                title="Winner, HackWave Hackathon (SNIST)",
                category="Hackathon",
                description="Won against 250+ teams with FIGMENT, a multi-model ML system for real-time UPI fraud analysis.",
                date_label="Nov 2025",
                source="EdgeProfile.tex, Ai_and_backend.tex",
                verification_status=VerificationStatus.VERIFIED,
            ))

        # Skills
        skill_map = {}
        for name, cat, src in VERIFIED_SKILLS:
            norm = name.lower()
            sk = db.query(MasterSkill).filter(MasterSkill.user_id == user.id, MasterSkill.normalized_name == norm).first()
            if not sk:
                sk = MasterSkill(
                    user_id=user.id, name=name, normalized_name=norm, category=cat,
                    proficiency="Verified (Resume)", source=src, verification_status=VerificationStatus.VERIFIED,
                )
                db.add(sk)
                db.flush()
            skill_map[norm] = sk

        # Projects
        proj_map = {}
        for pd in VERIFIED_PROJECTS:
            pr = db.query(MasterProject).filter(MasterProject.user_id == user.id, MasterProject.title == pd["title"]).first()
            if not pr:
                pr = MasterProject(user_id=user.id, verification_status=VerificationStatus.VERIFIED, **pd)
                db.add(pr)
                db.flush()
            proj_map[pd["title"]] = pr

        # Ingest BOTH Original LaTeX Resumes immutably into Supabase DB + Private Storage
        originals = [
            {
                "filename": "EdgeProfile.tex",
                "name": "Original — Edge AI / On-Device AI (EdgeProfile.tex)",
                "target_role": "Edge AI / On-Device AI / LLM Inference",
                "summary": "Information Technology undergraduate (2027) focused on edge AI: on-device LLM inference, mobile RAG and memory-constrained optimization. Built offline LLM software on Android with C++ (llama.cpp), JNI and Kotlin.",
                "profiles": ["edge-ai-on-device", "software-development-sde"],
                "projects": ["Porting Large Language Models to Mobile Devices", "FIGMENT Shield", "Adaptive RAG System"],
                "skill_filter": lambda s: "EdgeProfile.tex" in s.source,
            },
            {
                "filename": "Ai_and_backend.tex",
                "name": "Original — AI/ML & Backend (Ai_and_backend.tex)",
                "target_role": "AI/ML & Backend Engineering",
                "summary": "Information Technology undergraduate skilled in AI/ML engineering, multi-agent systems, and backend development using Python, LLMs, and agentic frameworks. Experienced building end-to-end AI-powered applications with NLP integration, REST APIs, and scalable backend systems.",
                "profiles": ["ai-ml-engineering", "backend-engineering", "ai-infra-llmops", "software-development-sde"],
                "projects": ["FIGMENT Shield", "Adaptive RAG System", "AI Powered Supply Chain Orchestration"],
                "skill_filter": lambda s: "Ai_and_backend.tex" in s.source,
            },
        ]

        for orig in originals:
            fpath = RESUMES_DIR / orig["filename"]
            raw_bytes = fpath.read_bytes()
            raw_text = raw_bytes.decode("utf-8", errors="ignore")
            fhash = hashlib.sha256(raw_bytes).hexdigest()
            save_original_file(orig["filename"], raw_bytes)

            # Upload original immutably to private Supabase Storage
            storage_path = f"originals/{orig['filename']}"
            up = supabase_storage.upload_bytes(storage_path, raw_bytes, "application/x-tex")
            print(f"UPLOAD {orig['filename']} -> {up}")

            res = db.query(Resume).filter(Resume.user_id == user.id, Resume.original_file_hash == fhash).first()
            if not res:
                res = Resume(
                    user_id=user.id,
                    name=orig["name"],
                    description=f"Immutable original resume uploaded from Resumes/{orig['filename']}",
                    target_role=orig["target_role"],
                    is_original=True,
                    original_filename=orig["filename"],
                    original_file_path=storage_path,
                    original_file_hash=fhash,
                    original_file_type="tex",
                    is_active=True,
                )
                db.add(res)
                db.flush()

                for slug in orig["profiles"]:
                    db.add(ProfileResumeMapping(career_profile_id=profile_map[slug].id, resume_id=res.id, is_primary=True))

                ver = ResumeVersion(
                    resume_id=res.id,
                    version_number=1,
                    label=f"Original ({orig['filename']})",
                    summary=orig["summary"],
                    layout_template="ats_single_column",
                    raw_extracted_text=raw_text,
                    tex_path=storage_path,
                    is_tailored=False,
                    is_approved=True,
                    content_json={"supabase_storage_path": storage_path, "original_file": orig["filename"]},
                )
                db.add(ver)
                db.flush()

                for idx, sk in enumerate(s for s in skill_map.values() if orig["skill_filter"](s)):
                    db.add(ResumeSkill(resume_version_id=ver.id, skill_id=sk.id, display_order=idx))
                for idx, pt in enumerate(orig["projects"]):
                    db.add(ResumeProject(resume_version_id=ver.id, project_id=proj_map[pt].id, display_order=idx))
                print(f"INGESTED RESUME: {res.name} (ver={ver.id[:8]})")
            else:
                print(f"ALREADY EXISTS: {res.name}")

        db.commit()
        print("DONE INGESTING REAL RESUMES & MASTER PROFILE INTO SUPABASE!")
    finally:
        db.close()


if __name__ == "__main__":
    main()
