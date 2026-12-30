"""Compiled LangGraph workflow runner with persistent DB-backed WorkflowRun tracking."""
from datetime import datetime, timezone
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agents.nodes import make_nodes
from app.agents.state import CareerPilotState
from app.models.enums import WorkflowStatus
from app.models.ops import WorkflowRun


def build_workflow_graph(db: Session):
    nodes = make_nodes(db)
    builder = StateGraph(CareerPilotState)
    builder.add_node("safety_gate", nodes["safety_gate"])
    builder.add_node("job_discovery", nodes["job_discovery"])
    builder.add_node("matching", nodes["matching"])
    builder.add_node("tailoring", nodes["tailoring"])
    builder.add_node("application_prep", nodes["application_prep"])
    builder.add_node("follow_up", nodes["follow_up"])
    builder.add_node("sheets_sync", nodes["sheets_sync"])

    builder.add_edge(START, "safety_gate")
    builder.add_edge("safety_gate", "job_discovery")
    builder.add_edge("job_discovery", "matching")
    builder.add_edge("matching", "tailoring")
    builder.add_edge("tailoring", "application_prep")
    builder.add_edge("application_prep", "follow_up")
    builder.add_edge("follow_up", "sheets_sync")
    builder.add_edge("sheets_sync", END)
    return builder.compile()


def execute_workflow(
    db: Session,
    user_id: str,
    workflow_type: str = "full_pipeline",
    trigger_source: str = "manual",
) -> WorkflowRun:
    run = WorkflowRun(
        workflow_type=workflow_type,
        trigger_source=trigger_source,
        status=WorkflowStatus.RUNNING,
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    try:
        graph = build_workflow_graph(db)
        initial_state: CareerPilotState = {
            "workflow_run_id": run.id,
            "workflow_type": workflow_type,
            "user_id": user_id,
            "errors": [],
        }
        final_state = graph.invoke(initial_state)
        run.status = WorkflowStatus.CANCELLED if final_state.get("paused") else WorkflowStatus.COMPLETED
        run.summary_stats = {
            "paused": final_state.get("paused", False),
            "discovered_count": final_state.get("discovered_count", 0),
            "matched_summary": final_state.get("matched_summary", {}),
            "tailored_count": final_state.get("tailored_count", 0),
            "prepared_count": final_state.get("prepared_count", 0),
            "follow_ups_summary": final_state.get("follow_ups_summary", {}),
            "sheets_summary": final_state.get("sheets_summary", {}),
        }
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
    except Exception as exc:
        run.status = WorkflowStatus.FAILED
        run.error_message = str(exc)
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)

    return run
