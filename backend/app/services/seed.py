"""Initializes Rayyan's verified profile, extensible example career profiles, public job sources, and schedules.
IMPORTANT: NEVER seeds fake jobs, fake recruiters, or fabricated project metrics.
"""
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.enums import VerificationStatus
from app.models.job import JobSource
from app.models.ops import IntegrationCredentialMetadata, NotificationPreference, ScheduledJob
from app.models.profile import CareerProfile, MasterEducation, User


DEFAULT_PROFILES = [
    {
        "name": "Edge AI / On-Device AI",
        "slug": "edge-ai-on-device",
        "description": "Quantization, on-device inference, mobile NPU/DSP optimization, and edge deployment.",
        "target_roles": ["Edge AI Engineer", "On-Device AI Engineer", "ML Optimization Engineer"],
        "keywords": ["edge ai", "on-device", "quantization", "onnx", "tflite", "tensorrt", "npu", "hexagon", "qnn", "pruning", "inference"],
        "priority": 10,
    },
    {
        "name": "Android Development",
        "slug": "android-development",
        "description": "Native Android applications, Kotlin, Jetpack Compose, NDK/JNI, and on-device AI integration.",
        "target_roles": ["Android Engineer", "Mobile Software Engineer", "Android Developer"],
        "keywords": ["android", "kotlin", "jetpack compose", "ndk", "jni", "gradle", "room", "mobile", "java"],
        "priority": 9,
    },
    {
        "name": "Embedded Systems / C++",
        "slug": "embedded-systems-cpp",
        "description": "Embedded firmware, C/C++, RTOS, low-level optimization, ARM, and hardware-software co-design.",
        "target_roles": ["Embedded Software Engineer", "C++ Engineer", "Firmware Engineer"],
        "keywords": ["embedded", "c++", "c", "rtos", "freertos", "arm", "stm32", "esp32", "firmware", "linux", "cmake", "cuda"],
        "priority": 9,
    },
    {
        "name": "AI / Machine Learning",
        "slug": "ai-ml-engineering",
        "description": "Machine learning, deep learning, PyTorch/TensorFlow model development, evaluation, and deployment.",
        "target_roles": ["AI/ML Engineer", "Machine Learning Engineer", "Applied AI Engineer"],
        "keywords": ["machine learning", "deep learning", "pytorch", "tensorflow", "nlp", "computer vision", "ml", "scikit-learn", "python"],
        "priority": 9,
    },
    {
        "name": "Generative AI / Agentic AI",
        "slug": "genai-agentic-ai",
        "description": "LLMs, RAG pipelines, multi-agent systems, LangGraph, tool-calling, and AI-native applications.",
        "target_roles": ["Generative AI Engineer", "Agentic AI Engineer", "LLM Engineer", "RAG Engineer", "AI Automation Engineer"],
        "keywords": ["generative ai", "genai", "llm", "rag", "agentic", "langgraph", "langchain", "multi-agent", "prompt", "gemini", "openai"],
        "priority": 10,
    },
    {
        "name": "AI Infrastructure / LLMOps",
        "slug": "ai-infra-llmops",
        "description": "Model serving, inference infrastructure, evaluation pipelines, Docker/Kubernetes, and MLOps.",
        "target_roles": ["AI Platform Engineer", "AI Infrastructure Engineer", "LLMOps Engineer"],
        "keywords": ["llmops", "mlops", "ai infrastructure", "ai platform", "vllm", "triton", "docker", "kubernetes", "inference", "serving"],
        "priority": 8,
    },
    {
        "name": "Backend Engineering",
        "slug": "backend-engineering",
        "description": "Scalable APIs, Python/FastAPI, Java/Spring Boot, PostgreSQL, distributed systems, and cloud.",
        "target_roles": ["Python Backend Developer", "Backend Engineer", "API Engineer"],
        "keywords": ["backend", "python", "fastapi", "django", "flask", "java", "spring boot", "postgresql", "redis", "rest api", "microservices"],
        "priority": 8,
    },
    {
        "name": "Software Engineering / SDE",
        "slug": "software-engineering-sde",
        "description": "Generalist full-time entry-level SDE, Graduate Engineer Trainee, and Associate Software Engineer roles.",
        "target_roles": ["Graduate Software Engineer", "Associate Software Engineer", "Graduate Engineer Trainee", "Software Engineer"],
        "keywords": ["software engineer", "sde", "graduate", "associate", "fresher", "entry-level", "trainee", "data structures", "algorithms"],
        "priority": 9,
    },
]

DEFAULT_JOB_SOURCES = [
    {"name": "Remotive Public API (Software & AI)", "source_type": "remotive", "identifier": "software-dev", "base_url": "https://remotive.com/api/remote-jobs"},
    {"name": "Arbeitnow Public Job Board", "source_type": "arbeitnow", "identifier": "all", "base_url": "https://www.arbeitnow.com/api/job-board-api"},
    {"name": "Greenhouse — Example AI Board (Configure Token)", "source_type": "greenhouse", "identifier": "anthropic", "base_url": "https://boards-api.greenhouse.io/v1/boards/anthropic/jobs", "is_enabled": False},
    {"name": "Lever — Example Board (Configure Token)", "source_type": "lever", "identifier": "netflix", "base_url": "https://api.lever.co/v0/postings/netflix", "is_enabled": False},
]

DEFAULT_SCHEDULES = [
    {"name": "Daily Job Discovery", "workflow_type": "job_discovery", "cron_expression": "0 8 * * *", "interval_minutes": 1440},
    {"name": "Job Matching & Eligibility", "workflow_type": "job_matching", "cron_expression": "30 8 * * *", "interval_minutes": 360},
    {"name": "Follow-Up Check", "workflow_type": "follow_up_check", "cron_expression": "0 10 * * 1-5", "interval_minutes": 720},
    {"name": "Google Sheets Sync", "workflow_type": "sheets_sync", "cron_expression": "0 18 * * *", "interval_minutes": 720},
]


def seed_database(db: Session) -> User:
    settings = get_settings()
    user = db.query(User).first()
    if not user:
        user = User(
            full_name="Rayyan Mujtaba Musab",
            email="ahmedrayyan728@gmail.com",
            degree="B.Tech Information Technology",
            college="Keshav Memorial Institute of Technology (KMIT), Hyderabad",
            graduation_year=2027,
            current_status="Final-year undergraduate",
            experience_level="Fresher / Entry-level",
            primary_location="Hyderabad, India",
            preferred_locations=["Hyderabad, India", "Bengaluru, India", "Remote India"],
            employment_preferences=[
                "Full-time entry-level engineering roles",
                "Graduate Engineer Trainee positions",
                "Internships",
                "Associate Software Engineer positions",
                "Internships with full-time conversion",
            ],
            technical_interests=[
                "Edge AI",
                "On-device AI",
                "Android development",
                "Embedded systems",
                "AI/ML engineering",
                "Generative AI",
                "Agentic AI",
                "LLM infrastructure",
                "Backend engineering",
                "Software engineering",
                "AI-native applications",
            ],
        )
        db.add(user)
        db.flush()

        db.add(
            MasterEducation(
                user_id=user.id,
                institution="Keshav Memorial Institute of Technology (KMIT), Hyderabad",
                degree="B.Tech",
                field_of_study="Information Technology",
                start_year=2023,
                end_year=2027,
                source="User verified profile specification",
                verification_status=VerificationStatus.VERIFIED,
            )
        )

    existing_slugs = {p.slug for p in db.query(CareerProfile).filter(CareerProfile.user_id == user.id).all()}
    for prof in DEFAULT_PROFILES:
        if prof["slug"] not in existing_slugs:
            db.add(CareerProfile(user_id=user.id, **prof))

    for src in DEFAULT_JOB_SOURCES:
        exists = (
            db.query(JobSource)
            .filter(JobSource.source_type == src["source_type"], JobSource.identifier == src["identifier"])
            .first()
        )
        if not exists:
            db.add(JobSource(
                name=src["name"],
                source_type=src["source_type"],
                identifier=src["identifier"],
                base_url=src["base_url"],
                is_enabled=src.get("is_enabled", True),
            ))

    now = datetime.now(timezone.utc)
    for sch in DEFAULT_SCHEDULES:
        if not db.query(ScheduledJob).filter(ScheduledJob.name == sch["name"]).first():
            db.add(ScheduledJob(
                name=sch["name"],
                workflow_type=sch["workflow_type"],
                cron_expression=sch["cron_expression"],
                interval_minutes=sch["interval_minutes"],
                is_enabled=True,
                next_run_at=now + timedelta(minutes=sch["interval_minutes"]),
            ))

    for channel in ["email", "telegram"]:
        if not db.query(NotificationPreference).filter(NotificationPreference.channel == channel).first():
            db.add(NotificationPreference(
                channel=channel,
                is_enabled=channel == "email" or bool(settings.telegram_bot_key),
                min_match_score=80,
                notify_events=[
                    "excellent_match",
                    "resume_approval_request",
                    "recruiter_response",
                    "interview_scheduled",
                    "follow_up_due",
                ],
            ))

    for prov in ["gmail", "gsheets", "telegram", "gemini", "supabase"]:
        if not db.query(IntegrationCredentialMetadata).filter(IntegrationCredentialMetadata.provider == prov).first():
            db.add(IntegrationCredentialMetadata(
                provider=prov,
                mode="unconfigured",
                status="NOT_VERIFIED",
                scopes=[],
            ))

    db.commit()
    db.refresh(user)
    return user
