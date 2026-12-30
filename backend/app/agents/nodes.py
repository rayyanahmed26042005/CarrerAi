"""LangGraph agent nodes with structured execution logging, retry safety, and deterministic guards."""
import time
from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from app.agents.state import CareerPilotState
from app.models.enums import EligibilityStatus, MatchClassification
from app.models.job import JobMatch
from app.models.ops import AgentExecutionLog
from app.models.profile import User
from app.services.application import prepare_application
from app.services.job_discovery import discover_all_enabled_sources
from app.services.matching import match_all_active_jobs
from app.services.outreach import process_due_follow_ups
from app.services.resume_generator import tailor_resume_for_job
from app.services.safety import check_quota, consume_quota, is_automation_paused
from app.services.sheets_service import sheets_service


def _log_step(
    db: Session,
    run_id: str,
    agent_name: str,
    status: str,
    duration_ms: int,
    output_summary: dict[str, Any],
    error: str | None = None,
) -> None:
    db.add(
        AgentExecutionLog(
            workflow_run_id=run_id,
            agent_name=agent_name,
            status=status,
            duration_ms=duration_ms,
            input_summary={},
            output_summary=output_summary,
            error_message=error,
        )
    )
    db.commit()


def make_nodes(db: Session):
    def safety_gate_node(state: CareerPilotState) -> CareerPilotState:
        t0 = time.monotonic()
        paused = is_automation_paused(db)
        out = {"paused": paused}
        _log_step(
            db,
            state["workflow_run_id"],
            "SafetyGateAgent",
            "PAUSED" if paused else "COMPLETED",
            int((time.monotonic() - t0) * 1000),
            out,
        )
        return {**state, "paused": paused}

    def job_discovery_node(state: CareerPilotState) -> CareerPilotState:
        if state.get("paused") or state.get("workflow_type") not in {"full_pipeline", "job_discovery"}:
            return state
        t0 = time.monotonic()
        allowed, q = check_quota(db, "job_discovery_runs")
        if not allowed:
            _log_step(
                db, state["workflow_run_id"], "JobDiscoveryAgent", "QUOTA_EXCEEDED",
                int((time.monotonic() - t0) * 1000), {"used": q.used_count, "limit": q.max_limit},
            )
            return state
        consume_quota(db, "job_discovery_runs")
        res = discover_all_enabled_sources(db, limit_per_source=15)
        _log_step(
            db, state["workflow_run_id"], "JobDiscoveryAgent", "COMPLETED",
            int((time.monotonic() - t0) * 1000),
            {"sources": res["sources_checked"], "fetched": res["total_fetched"], "inserted": res["total_inserted"]},
        )
        return {**state, "discovered_count": res["total_inserted"]}

    def matching_node(state: CareerPilotState) -> CareerPilotState:
        if state.get("paused") or state.get("workflow_type") not in {"full_pipeline", "job_matching", "job_discovery"}:
            return state
        t0 = time.monotonic()
        user = db.query(User).filter(User.id == state["user_id"]).first()
        if not user:
            return state
        summary = match_all_active_jobs(db, user)
        _log_step(
            db, state["workflow_run_id"], "MatchingAndEligibilityAgent", "COMPLETED",
            int((time.monotonic() - t0) * 1000), summary,
        )
        return {**state, "matched_summary": summary}

    def tailoring_node(state: CareerPilotState) -> CareerPilotState:
        if state.get("paused") or state.get("workflow_type") not in {"full_pipeline", "resume_tailoring"}:
            return state
        t0 = time.monotonic()
        user = db.query(User).filter(User.id == state["user_id"]).first()
        if not user:
            return state
        tailored = 0
        top_matches = (
            db.query(JobMatch)
            .filter(
                JobMatch.eligibility_status == EligibilityStatus.ELIGIBLE,
                JobMatch.classification.in_([MatchClassification.EXCELLENT, MatchClassification.STRONG]),
            )
            .order_by(JobMatch.overall_score.desc())
            .limit(3)
            .all()
        )
        for m in top_matches:
            allowed, _ = check_quota(db, "resume_generations")
            if not allowed:
                break
            consume_quota(db, "resume_generations")
            tailor_resume_for_job(db, user, m.job, base_version=m.best_resume_version)
            tailored += 1
        _log_step(
            db, state["workflow_run_id"], "ResumeTailoringAgent", "COMPLETED",
            int((time.monotonic() - t0) * 1000), {"tailored_versions": tailored},
        )
        return {**state, "tailored_count": tailored}

    def application_prep_node(state: CareerPilotState) -> CareerPilotState:
        if state.get("paused") or state.get("workflow_type") not in {"full_pipeline", "application_prep"}:
            return state
        t0 = time.monotonic()
        user = db.query(User).filter(User.id == state["user_id"]).first()
        if not user:
            return state
        prepared = 0
        top_matches = (
            db.query(JobMatch)
            .filter(
                JobMatch.eligibility_status == EligibilityStatus.ELIGIBLE,
                JobMatch.classification.in_([MatchClassification.EXCELLENT, MatchClassification.STRONG]),
            )
            .order_by(JobMatch.overall_score.desc())
            .limit(5)
            .all()
        )
        for m in top_matches:
            allowed, _ = check_quota(db, "applications_prepared")
            if not allowed:
                break
            _, created = prepare_application(db, user, m.job)
            if created:
                consume_quota(db, "applications_prepared")
                prepared += 1
        _log_step(
            db, state["workflow_run_id"], "ApplicationPrepAgent", "COMPLETED",
            int((time.monotonic() - t0) * 1000), {"prepared": prepared},
        )
        return {**state, "prepared_count": prepared}

    def follow_up_node(state: CareerPilotState) -> CareerPilotState:
        if state.get("paused") or state.get("workflow_type") not in {"full_pipeline", "follow_up_check"}:
            return state
        t0 = time.monotonic()
        summary = process_due_follow_ups(db)
        _log_step(
            db, state["workflow_run_id"], "FollowUpAgent", "COMPLETED",
            int((time.monotonic() - t0) * 1000), summary,
        )
        return {**state, "follow_ups_summary": summary}

    def sheets_sync_node(state: CareerPilotState) -> CareerPilotState:
        if state.get("paused") or state.get("workflow_type") not in {"full_pipeline", "sheets_sync"}:
            return state
        t0 = time.monotonic()
        summary = sheets_service.sync_to_sheets(db)
        _log_step(
            db, state["workflow_run_id"], "TrackingSheetsSyncAgent", "COMPLETED",
            int((time.monotonic() - t0) * 1000), summary,
        )
        return {**state, "sheets_summary": summary}

    return {
        "safety_gate": safety_gate_node,
        "job_discovery": job_discovery_node,
        "matching": matching_node,
        "tailoring": tailoring_node,
        "application_prep": application_prep_node,
        "follow_up": follow_up_node,
        "sheets_sync": sheets_sync_node,
    }
