from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any, Callable, Coroutine

from app.config import Settings
from app.gemini_client import GeminiTriageClient
from app.models import (
    AssetType,
    DispatchAction,
    IncidentRecord,
    IncidentStatus,
    SeverityLevel,
    SupervisorReviewRequest,
    TelemetryEvent,
    WorkOrder,
    utc_now_iso,
)
from app.storage import IncidentStore


def load_sops(sops_path: str) -> list[dict[str, Any]]:
    path = Path(sops_path)
    return json.loads(path.read_text(encoding="utf-8"))


class PumpPulsePipeline:
    """4-stage autonomous forecourt triage pipeline:
    01 Ingest -> 02 Classify (Decisions API) -> 03 Diagnose (Gemini 4) -> 04 Dispatch / HITL Guardrail.
    """

    def __init__(self, settings: Settings, store: IncidentStore) -> None:
        self._settings = settings
        self._store = store
        self._sops = load_sops(settings.sops_path)
        self._gemini = GeminiTriageClient(settings, self._sops)
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    @property
    def sops(self) -> list[dict[str, Any]]:
        return self._sops

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(q)

    async def _broadcast(self, event_type: str, payload: dict[str, Any]) -> None:
        message = {"type": event_type, "payload": payload}
        stale: list[asyncio.Queue[dict[str, Any]]] = []
        for q in self._subscribers:
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                stale.append(q)
        for q in stale:
            self._subscribers.discard(q)

    async def process_event(self, event: TelemetryEvent) -> IncidentRecord:
        # Stage 01 Ingest -> Stage 02 Classify (Gemini Decisions API)
        classification = await self._gemini.classify_with_decisions_api(event)

        # Stage 03 Diagnose (Gemini 4 Hydrogen or Gemini 4 Neon)
        diagnosis = await self._gemini.diagnose_with_gemini4(event, classification)

        # Stage 04 Dispatch + Human-in-the-Loop Guardrail
        incident_id = f"INC-{uuid.uuid4().hex[:8].upper()}"
        guardrail_triggered = False
        guardrail_reason: str | None = None
        work_order: WorkOrder | None = None

        if classification.is_noisy_false_positive or classification.severity == SeverityLevel.NOISE:
            dispatch_action = DispatchAction.SUPPRESSED_NOISE
            status = IncidentStatus.SUPPRESSED
        elif classification.is_safety_critical:
            dispatch_action = DispatchAction.ESCALATED_SUPERVISOR
            status = IncidentStatus.AWAITING_SUPERVISOR
            guardrail_triggered = True
            guardrail_reason = (
                f"Safety-critical fault ({classification.fault_category}) requires mandatory "
                "station supervisor verification & physical LOTO clearance."
            )
        elif classification.overall_confidence < self._settings.confidence_threshold:
            dispatch_action = DispatchAction.ESCALATED_SUPERVISOR
            status = IncidentStatus.AWAITING_SUPERVISOR
            guardrail_triggered = True
            guardrail_reason = (
                f"Confidence {classification.overall_confidence:.2f} is below guardrail threshold "
                f"({self._settings.confidence_threshold:.2f}); escalated to supervisor."
            )
        else:
            dispatch_action = DispatchAction.AUTO_WORK_ORDER
            status = IncidentStatus.DISPATCHED
            work_order = self._create_work_order(
                incident_id=incident_id,
                event=event,
                severity=classification.severity.value,
                sop_id=diagnosis.matched_sop_id,
                title=diagnosis.matched_sop_title,
                steps=diagnosis.remediation_steps,
                parts=diagnosis.recommended_parts,
                est_minutes=diagnosis.estimated_fix_minutes,
                approved_by="PumpPulse Autonomous Dispatch",
            )
            self._store.save_work_order(work_order)

        incident = IncidentRecord(
            incident_id=incident_id,
            telemetry=event,
            classification=classification,
            diagnosis=diagnosis,
            dispatch_action=dispatch_action,
            guardrail_triggered=guardrail_triggered,
            guardrail_reason=guardrail_reason,
            status=status,
            work_order_id=work_order.work_order_id if work_order else None,
        )
        self._store.save_incident(incident)

        await self._broadcast(
            "incident_created",
            {
                "incident": incident.model_dump(),
                "work_order": work_order.model_dump() if work_order else None,
            },
        )
        return incident

    async def review_incident(
        self, incident_id: str, review: SupervisorReviewRequest
    ) -> IncidentRecord | None:
        incident = self._store.get_incident(incident_id)
        if incident is None:
            return None

        work_order: WorkOrder | None = None
        if review.decision == "APPROVE_WORK_ORDER":
            incident.status = IncidentStatus.DISPATCHED
            incident.dispatch_action = DispatchAction.AUTO_WORK_ORDER
            if not incident.work_order_id:
                work_order = self._create_work_order(
                    incident_id=incident.incident_id,
                    event=incident.telemetry,
                    severity=incident.classification.severity.value,
                    sop_id=incident.diagnosis.matched_sop_id,
                    title=incident.diagnosis.matched_sop_title,
                    steps=incident.diagnosis.remediation_steps,
                    parts=incident.diagnosis.recommended_parts,
                    est_minutes=incident.diagnosis.estimated_fix_minutes,
                    approved_by=review.supervisor_name,
                )
                self._store.save_work_order(work_order)
                incident.work_order_id = work_order.work_order_id
        elif review.decision == "FALSE_POSITIVE":
            incident.status = IncidentStatus.SUPPRESSED
            incident.dispatch_action = DispatchAction.SUPPRESSED_NOISE
        elif review.decision == "RESOLVED_ONSITE":
            incident.status = IncidentStatus.RESOLVED

        incident.supervisor_notes = f"[{review.supervisor_name}] {review.notes}".strip()
        incident.updated_at = utc_now_iso()
        self._store.save_incident(incident)

        await self._broadcast(
            "incident_updated",
            {
                "incident": incident.model_dump(),
                "work_order": work_order.model_dump() if work_order else None,
            },
        )
        return incident

    @staticmethod
    def _create_work_order(
        incident_id: str,
        event: TelemetryEvent,
        severity: str,
        sop_id: str,
        title: str,
        steps: list[str],
        parts: list[str],
        est_minutes: int,
        approved_by: str,
    ) -> WorkOrder:
        team = (
            "EV High-Voltage Field Engineer"
            if event.asset_type == AssetType.EV_CHARGER
            else "PESO-Certified Forecourt Technician"
        )
        return WorkOrder(
            work_order_id=f"WO-{uuid.uuid4().hex[:7].upper()}",
            incident_id=incident_id,
            station_id=event.station_id,
            station_name=event.station_name,
            asset_id=event.asset_id,
            priority=severity,
            assigned_team=team,
            sop_id=sop_id,
            title=title,
            steps=steps,
            required_parts=parts,
            estimated_fix_minutes=est_minutes,
            approved_by=approved_by,
        )
