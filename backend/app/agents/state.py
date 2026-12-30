from typing import Any, TypedDict


class CareerPilotState(TypedDict, total=False):
    workflow_run_id: str
    workflow_type: str
    user_id: str
    paused: bool
    discovered_count: int
    matched_summary: dict[str, Any]
    tailored_count: int
    prepared_count: int
    follow_ups_summary: dict[str, Any]
    sheets_summary: dict[str, Any]
    errors: list[str]
    logs: list[dict[str, Any]]
