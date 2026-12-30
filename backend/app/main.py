"""CareerPilot AI — FastAPI Application Entrypoint."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import applications, jobs, ops, outreach, profile, resumes, telegram
from app.config import get_settings
from app.database import SessionLocal, init_db
from app.services.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    description="Autonomous Multi-Profile Job Search, Resume Management, Applications & Recruiter Outreach Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(profile.router)
app.include_router(resumes.router)
app.include_router(jobs.router)
app.include_router(applications.router)
app.include_router(outreach.router)
app.include_router(ops.router)
app.include_router(telegram.router)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "version": "1.0.0"}
