"""Durable DB-backed background worker / Cloud Run Job entrypoint.
Run one cycle:  python -m app.worker --once
Run continuously: python -m app.worker
"""
import argparse
import logging
import time
from datetime import datetime, timedelta, timezone

from app.agents.graph import execute_workflow
from app.database import SessionLocal, init_db
from app.models.ops import ScheduledJob
from app.models.profile import User
from app.services.seed import seed_database

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("careerpilot.worker")


def run_due_jobs() -> int:
    init_db()
    db = SessionLocal()
    executed = 0
    try:
        user = seed_database(db)
        if user.automation_paused:
            logger.info("Automation is paused globally; skipping scheduled jobs.")
            return 0
        now = datetime.now(timezone.utc)
        due = (
            db.query(ScheduledJob)
            .filter(ScheduledJob.is_enabled.is_(True), ScheduledJob.next_run_at <= now)
            .all()
        )
        for sch in due:
            logger.info("Executing scheduled job: %s (%s)", sch.name, sch.workflow_type)
            run = execute_workflow(db, user.id, workflow_type=sch.workflow_type, trigger_source=f"scheduler:{sch.name}")
            sch.last_run_at = now
            sch.next_run_at = now + timedelta(minutes=sch.interval_minutes)
            sch.last_status = run.status.value
            db.commit()
            executed += 1
    finally:
        db.close()
    return executed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CareerPilot AI durable worker")
    parser.add_argument("--once", action="store_true", help="Run due jobs once and exit (for Cloud Run Jobs / Cron)")
    parser.add_argument("--poll-seconds", type=int, default=60, help="Polling interval for continuous worker mode")
    args = parser.parse_args()

    if args.once:
        count = run_due_jobs()
        logger.info("One-shot worker completed. Executed %d job(s).", count)
    else:
        logger.info("Starting continuous worker (poll=%ds)...", args.poll_seconds)
        while True:
            run_due_jobs()
            time.sleep(args.poll_seconds)
