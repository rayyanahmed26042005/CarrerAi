import os
import subprocess
import sys
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.database import Base, SessionLocal, engine
from app.models.profile import CareerProfile, User
from app.repositories import BaseRepository, DuplicateRecordError


def test_url_normalization_and_psql_detection():
    s1 = Settings(database_url="postgresql://u:p@db.example.supabase.co:5432/postgres")
    assert s1.normalized_database_url.startswith("postgresql+psycopg://")
    assert "sslmode=require" in s1.normalized_database_url
    assert s1.is_psql_command is False

    s2 = Settings(database_url="postgres://u:p@db.example.supabase.co:5432/postgres")
    assert s2.normalized_database_url.startswith("postgresql+psycopg://")

    s3 = Settings(database_url="psql -h aws-1-eu-central-1.pooler.supabase.com -p 5432 -d postgres -U postgres.xyz")
    assert s3.is_psql_command is True


def test_health_endpoints_and_storage_status():
    from app.main import app
    with TestClient(app) as client:
        r_db = client.get("/api/v1/health/db")
        assert r_db.status_code == 200
        assert "connected" in r_db.json()

        r_st = client.get("/api/v1/health/storage")
        assert r_st.status_code == 200
        assert r_st.json()["bucket"] == "careerpilot-resumes"
        assert r_st.json()["private"] is True


def test_repository_crud_and_duplicate_prevention():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user_repo = BaseRepository(db, User)
        prof_repo = BaseRepository(db, CareerProfile)
        user = db.query(User).first()
        if not user:
            user = user_repo.create(User(full_name="Test User", email="repo_test@example.com"))

        slug = "unique-db-foundation-slug"
        existing = db.query(CareerProfile).filter(CareerProfile.user_id == user.id, CareerProfile.slug == slug).first()
        if existing:
            db.delete(existing)
            db.commit()

        p1 = prof_repo.create(CareerProfile(user_id=user.id, name="Test Profile", slug=slug))
        assert p1.id

        with pytest.raises(DuplicateRecordError):
            prof_repo.create(CareerProfile(user_id=user.id, name="Duplicate Profile", slug=slug))

        prof_repo.delete(p1)
    finally:
        db.close()


def test_alembic_migration_upgrade_and_downgrade():
    tmp_dir = tempfile.mkdtemp(prefix="careerpilot_alembic_")
    db_path = Path(tmp_dir, "mig.db").as_posix()
    # Explicitly clear DIRECT_URL so Alembic tests NEVER touch a live .env database!
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path}", "DIRECT_URL": ""}
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_exe = str(backend_dir / ".venv" / "Scripts" / "alembic.exe")
    if not Path(alembic_exe).exists():
        alembic_exe = "alembic"

    up = subprocess.run([alembic_exe, "upgrade", "head"], cwd=str(backend_dir), env=env, capture_output=True, text=True)
    assert up.returncode == 0, f"upgrade failed: {up.stderr}\n{up.stdout}"

    down = subprocess.run([alembic_exe, "downgrade", "base"], cwd=str(backend_dir), env=env, capture_output=True, text=True)
    assert down.returncode == 0, f"downgrade failed: {down.stderr}\n{down.stdout}"
