from __future__ import annotations

import uuid

from app.models import DispatchAction, HealthCheckSweepResult
from app.pipeline import PumpPulsePipeline
from app.simulator import INDIA_STATIONS, generate_random_forecourt_batch
from app.storage import IncidentStore


async def run_health_check_sweep(
    pipeline: PumpPulsePipeline,
    store: IncidentStore,
    trigger_source: str = "ANTIGRAVITY_CRON",
    event_count: int = 2,
) -> HealthCheckSweepResult:
    """Executes a scheduled Google Antigravity autonomous forecourt health-check sweep."""
    events = generate_random_forecourt_batch(count=event_count)
    auto_wo = 0
    escalated = 0
    suppressed = 0
    latencies: list[float] = []

    for evt in events:
        inc = await pipeline.process_event(evt)
        latencies.append(inc.classification.latency_ms)
        if inc.dispatch_action == DispatchAction.AUTO_WORK_ORDER:
            auto_wo += 1
        elif inc.dispatch_action == DispatchAction.ESCALATED_SUPERVISOR:
            escalated += 1
        else:
            suppressed += 1

    avg_lat = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    total_assets = sum(len(s["assets"]) for s in INDIA_STATIONS)
    sweep = HealthCheckSweepResult(
        sweep_id=f"SWP-{uuid.uuid4().hex[:7].upper()}",
        trigger_source=trigger_source,
        stations_scanned=len(INDIA_STATIONS),
        assets_checked=total_assets,
        events_ingested=len(events),
        auto_work_orders=auto_wo,
        supervisor_escalations=escalated,
        noise_suppressed=suppressed,
        avg_triage_latency_ms=avg_lat,
        summary=(
            f"Scanned {len(INDIA_STATIONS)} Indian forecourts ({total_assets} assets): "
            f"{auto_wo} auto work orders, {escalated} supervisor escalations, {suppressed} noisy alerts suppressed."
        ),
    )
    store.save_sweep(sweep)
    return sweep
