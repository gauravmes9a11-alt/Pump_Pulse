from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AssetType(str, Enum):
    FUEL_DISPENSER = "FUEL_DISPENSER"
    ATG_TANK = "ATG_TANK"
    EV_CHARGER = "EV_CHARGER"


class SeverityLevel(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"
    NOISE = "NOISE"


class DispatchAction(str, Enum):
    AUTO_WORK_ORDER = "AUTO_WORK_ORDER"
    ESCALATED_SUPERVISOR = "ESCALATED_SUPERVISOR"
    SUPPRESSED_NOISE = "SUPPRESSED_NOISE"


class IncidentStatus(str, Enum):
    OPEN = "OPEN"
    AWAITING_SUPERVISOR = "AWAITING_SUPERVISOR"
    DISPATCHED = "DISPATCHED"
    RESOLVED = "RESOLVED"
    SUPPRESSED = "SUPPRESSED"


class TelemetryEvent(BaseModel):
    """Stage 01 Ingest payload: live forecourt telemetry, optional photo, and SOP context."""

    event_id: str = Field(default_factory=lambda: f"EVT-{int(datetime.now(timezone.utc).timestamp() * 1000)}")
    station_id: str = Field(..., examples=["BLR-IND-042"])
    station_name: str = Field(default="Indiranagar Mobility Hub")
    city: str = Field(default="Bengaluru")
    asset_id: str = Field(..., examples=["MPD-02", "EV-DC-01"])
    asset_type: AssetType
    timestamp: str = Field(default_factory=utc_now_iso)
    raw_logs: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    photo_base64: Optional[str] = Field(default=None, description="Optional base64-encoded dispenser/bay photo")
    photo_caption: Optional[str] = Field(default=None, description="Optional visual inspection note")
    sop_hint: Optional[str] = Field(default=None)
    source: str = Field(default="LIVE_SIMULATOR")


class DecisionQuestionResult(BaseModel):
    question_id: str
    question_type: str
    value: Any
    confidence: float = Field(ge=0.0, le=1.0)
    probabilities: dict[str, float] = Field(default_factory=dict)


class DecisionTriage(BaseModel):
    """Stage 02 Classify output from Gemini Decisions API (gemini-decision-1)."""

    model_used: str
    mode: str  # "LIVE_GEMINI" or "SIMULATED"
    latency_ms: float
    severity: SeverityLevel
    fault_category: str
    is_safety_critical: bool
    is_noisy_false_positive: bool
    requires_deep_reasoning: bool
    overall_confidence: float = Field(ge=0.0, le=1.0)
    urgency_score: float = Field(ge=0.0, le=10.0)
    questions: list[DecisionQuestionResult] = Field(default_factory=list)


class DiagnosisPlan(BaseModel):
    """Stage 03 Diagnose output from Gemini 4 Hydrogen / Neon."""

    model_used: str  # gemini-4-hydrogen or gemini-4-neon
    mode: str  # "LIVE_GEMINI" or "SIMULATED"
    latency_ms: float
    root_cause_summary: str
    reasoning_trace: list[str] = Field(default_factory=list)
    matched_sop_id: str
    matched_sop_title: str
    remediation_steps: list[str] = Field(default_factory=list)
    estimated_fix_minutes: int = 30
    recommended_parts: list[str] = Field(default_factory=list)
    revenue_at_risk_inr_per_hr: int = 0


class WorkOrder(BaseModel):
    work_order_id: str
    incident_id: str
    station_id: str
    station_name: str
    asset_id: str
    priority: str
    assigned_team: str
    sop_id: str
    title: str
    steps: list[str]
    required_parts: list[str] = Field(default_factory=list)
    estimated_fix_minutes: int
    status: str = "DISPATCHED"
    created_at: str = Field(default_factory=utc_now_iso)
    approved_by: Optional[str] = None


class IncidentRecord(BaseModel):
    """Complete 4-stage PumpPulse incident document stored in Firestore / local store."""

    incident_id: str
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
    telemetry: TelemetryEvent
    classification: DecisionTriage
    diagnosis: DiagnosisPlan
    dispatch_action: DispatchAction
    guardrail_triggered: bool
    guardrail_reason: Optional[str] = None
    status: IncidentStatus
    work_order_id: Optional[str] = None
    supervisor_notes: Optional[str] = None


class SupervisorReviewRequest(BaseModel):
    supervisor_name: str = Field(default="Station Supervisor")
    decision: str = Field(..., pattern="^(APPROVE_WORK_ORDER|FALSE_POSITIVE|RESOLVED_ONSITE)$")
    notes: str = Field(default="")


class HealthCheckSweepResult(BaseModel):
    sweep_id: str
    trigger_source: str
    ran_at: str = Field(default_factory=utc_now_iso)
    stations_scanned: int
    assets_checked: int
    events_ingested: int
    auto_work_orders: int
    supervisor_escalations: int
    noise_suppressed: int
    avg_triage_latency_ms: float
    summary: str


class ForecourtStation(BaseModel):
    station_id: str
    name: str
    city: str
    highway_or_zone: str
    fuel_bays: int
    ev_chargers: int
    health_status: str = "HEALTHY"
    open_incidents: int = 0
    assets: list[dict[str, Any]] = Field(default_factory=list)
