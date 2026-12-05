from __future__ import annotations

import asyncio
from pathlib import Path

from app.config import Settings
from app.models import DispatchAction, IncidentStatus, SupervisorReviewRequest
from app.pipeline import PumpPulsePipeline
from app.simulator import build_scenario_event
from app.storage import IncidentStore


def _make_pipeline(tmp_path: Path) -> PumpPulsePipeline:
    settings = Settings(
        local_store_path=str(tmp_path / "store.json"),
        enable_background_health_checks=False,
        gemini_api_key="",
        google_cloud_project="",
    )
    store = IncidentStore(settings)
    return PumpPulsePipeline(settings, store)


def test_vapor_lock_auto_dispatches_work_order(tmp_path: Path) -> None:
    pipeline = _make_pipeline(tmp_path)
    event = build_scenario_event("vapor_lock")
    incident = asyncio.run(pipeline.process_event(event))

    assert incident.classification.fault_category == "VAPOR_LOCK_OR_FLOW_DROP"
    assert incident.classification.is_safety_critical is False
    assert incident.diagnosis.model_used == "gemini-4-hydrogen"
    assert incident.dispatch_action == DispatchAction.AUTO_WORK_ORDER
    assert incident.status == IncidentStatus.DISPATCHED
    assert incident.work_order_id is not None


def test_safety_critical_leak_triggers_hitl_guardrail_and_neon(tmp_path: Path) -> None:
    pipeline = _make_pipeline(tmp_path)
    event = build_scenario_event("hydrocarbon_leak")
    incident = asyncio.run(pipeline.process_event(event))

    assert incident.classification.is_safety_critical is True
    assert incident.diagnosis.model_used == "gemini-4-neon"
    assert incident.guardrail_triggered is True
    assert incident.dispatch_action == DispatchAction.ESCALATED_SUPERVISOR
    assert incident.status == IncidentStatus.AWAITING_SUPERVISOR
    assert incident.work_order_id is None

    # Supervisor approves work order after physical inspection
    reviewed = asyncio.run(
        pipeline.review_incident(
            incident.incident_id,
            SupervisorReviewRequest(
                supervisor_name="Raghav Rao",
                decision="APPROVE_WORK_ORDER",
                notes="Shear valve coupling inspected, cleared for repair.",
            ),
        )
    )
    assert reviewed is not None
    assert reviewed.status == IncidentStatus.DISPATCHED
    assert reviewed.work_order_id is not None


def test_low_confidence_drift_escalates_to_supervisor(tmp_path: Path) -> None:
    pipeline = _make_pipeline(tmp_path)
    event = build_scenario_event("ambiguous_drift")
    incident = asyncio.run(pipeline.process_event(event))

    assert incident.classification.overall_confidence < 0.82
    assert incident.guardrail_triggered is True
    assert incident.status == IncidentStatus.AWAITING_SUPERVISOR


def test_noisy_chatter_is_suppressed(tmp_path: Path) -> None:
    pipeline = _make_pipeline(tmp_path)
    event = build_scenario_event("noisy_chatter")
    incident = asyncio.run(pipeline.process_event(event))

    assert incident.classification.is_noisy_false_positive is True
    assert incident.dispatch_action == DispatchAction.SUPPRESSED_NOISE
    assert incident.status == IncidentStatus.SUPPRESSED
    assert incident.work_order_id is None
