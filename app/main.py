from __future__ import annotations

import asyncio
import base64
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.health_check import run_health_check_sweep
from app.models import (
    AssetType,
    DispatchAction,
    IncidentStatus,
    SupervisorReviewRequest,
    TelemetryEvent,
)
from app.pipeline import PumpPulsePipeline
from app.simulator import SCENARIOS, build_scenario_event, list_station_summaries
from app.storage import IncidentStore

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def create_app(custom_settings: Optional[Settings] = None) -> FastAPI:
    settings = custom_settings or get_settings()
    store = IncidentStore(settings)
    pipeline = PumpPulsePipeline(settings, store)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Seed initial demo telemetry if store is empty
        if not store.list_incidents(limit=1):
            for key in ("ccs2_overheat", "hydrocarbon_leak", "noisy_chatter"):
                await pipeline.process_event(
                    build_scenario_event(key, source="STARTUP_SEED")
                )

        bg_task: Optional[asyncio.Task[Any]] = None
        if settings.enable_background_health_checks:
            async def _periodic_antigravity_sweep() -> None:
                while True:
                    await asyncio.sleep(settings.health_check_interval_seconds)
                    try:
                        await run_health_check_sweep(
                            pipeline,
                            store,
                            trigger_source="ANTIGRAVITY_AUTO_TIMER",
                            event_count=1,
                        )
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        pass

            bg_task = asyncio.create_task(_periodic_antigravity_sweep())

        try:
            yield
        finally:
            if bg_task is not None:
                bg_task.cancel()
                try:
                    await bg_task
                except asyncio.CancelledError:
                    pass

    app = FastAPI(
        title="PumpPulse AI",
        description="Autonomous operations and anomaly-triage agent for India's fuel and EV forecourts.",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.store = store
    app.state.pipeline = pipeline

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": settings.app_name,
            "gemini_mode": "LIVE_GEMINI" if settings.live_gemini_enabled else "SIMULATED",
            "decisions_model": settings.decisions_model,
            "fast_model": settings.fast_model,
            "reasoning_model": settings.reasoning_model,
            "storage_backend": store.backend_name,
        }

    @app.get("/api/overview")
    async def get_overview() -> dict[str, Any]:
        incidents = store.list_incidents(limit=100)
        work_orders = store.list_work_orders(limit=100)
        sweeps = store.list_sweeps(limit=10)
        stations = list_station_summaries(incidents)

        total = len(incidents)
        suppressed = sum(
            1 for inc in incidents if inc.dispatch_action == DispatchAction.SUPPRESSED_NOISE
        )
        awaiting_hitl = sum(
            1 for inc in incidents if inc.status == IncidentStatus.AWAITING_SUPERVISOR
        )
        auto_dispatched = sum(
            1 for inc in incidents if inc.dispatch_action == DispatchAction.AUTO_WORK_ORDER
        )
        avg_latency = (
            round(
                sum(inc.classification.latency_ms for inc in incidents) / total,
                2,
            )
            if total
            else 0.0
        )
        revenue_protected_inr = sum(
            inc.diagnosis.revenue_at_risk_inr_per_hr
            for inc in incidents
            if inc.status in (IncidentStatus.DISPATCHED, IncidentStatus.RESOLVED)
        )

        return {
            "runtime": {
                "gemini_mode": "LIVE_GEMINI" if settings.live_gemini_enabled else "SIMULATED",
                "storage_backend": store.backend_name,
                "decisions_model": settings.decisions_model,
                "fast_model": settings.fast_model,
                "reasoning_model": settings.reasoning_model,
                "confidence_threshold": settings.confidence_threshold,
                "health_check_interval_seconds": settings.health_check_interval_seconds,
            },
            "metrics": {
                "total_events_triaged": total,
                "awaiting_supervisor": awaiting_hitl,
                "auto_work_orders": auto_dispatched,
                "noise_suppressed": suppressed,
                "noise_reduction_pct": round((suppressed / total) * 100, 1) if total else 0.0,
                "avg_decisions_latency_ms": avg_latency,
                "active_work_orders": len(work_orders),
                "revenue_protected_inr_hr": revenue_protected_inr,
            },
            "stations": [s.model_dump() for s in stations],
            "recent_sweeps": [sw.model_dump() for sw in sweeps],
        }

    @app.get("/api/incidents")
    async def list_incidents(limit: int = 50) -> list[dict[str, Any]]:
        return [inc.model_dump() for inc in store.list_incidents(limit=limit)]

    @app.get("/api/incidents/{incident_id}")
    async def get_incident(incident_id: str) -> dict[str, Any]:
        inc = store.get_incident(incident_id)
        if inc is None:
            raise HTTPException(status_code=404, detail="Incident not found")
        return inc.model_dump()

    @app.post("/api/triage")
    async def triage_telemetry(event: TelemetryEvent) -> dict[str, Any]:
        inc = await pipeline.process_event(event)
        return inc.model_dump()

    @app.post("/api/triage/upload")
    async def triage_multimodal_upload(
        station_id: str = Form("BLR-IND-042"),
        station_name: str = Form("Indiranagar 100ft Mobility Hub"),
        city: str = Form("Bengaluru"),
        asset_id: str = Form("MPD-02"),
        asset_type: AssetType = Form(AssetType.FUEL_DISPENSER),
        raw_logs: str = Form("WARN Dispenser telemetry anomaly reported by attendant"),
        metrics_json: str = Form("{}"),
        photo_caption: str = Form(""),
        photo: Optional[UploadFile] = File(default=None),
    ) -> dict[str, Any]:
        try:
            parsed_metrics = json.loads(metrics_json) if metrics_json.strip() else {}
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid metrics_json: {exc}")

        photo_b64: Optional[str] = None
        if photo is not None:
            raw_bytes = await photo.read()
            if raw_bytes:
                photo_b64 = base64.b64encode(raw_bytes).decode("ascii")

        event = TelemetryEvent(
            station_id=station_id,
            station_name=station_name,
            city=city,
            asset_id=asset_id,
            asset_type=asset_type,
            raw_logs=[line.strip() for line in raw_logs.splitlines() if line.strip()],
            metrics=parsed_metrics,
            photo_base64=photo_b64,
            photo_caption=photo_caption or None,
            source="MULTIMODAL_UPLOAD",
        )
        inc = await pipeline.process_event(event)
        return inc.model_dump()

    @app.post("/api/incidents/{incident_id}/review")
    async def review_incident(
        incident_id: str, review: SupervisorReviewRequest
    ) -> dict[str, Any]:
        updated = await pipeline.review_incident(incident_id, review)
        if updated is None:
            raise HTTPException(status_code=404, detail="Incident not found")
        return updated.model_dump()

    @app.get("/api/work-orders")
    async def list_work_orders(limit: int = 50) -> list[dict[str, Any]]:
        return [wo.model_dump() for wo in store.list_work_orders(limit=limit)]

    @app.get("/api/sops")
    async def list_sops() -> list[dict[str, Any]]:
        return pipeline.sops

    @app.get("/api/scenarios")
    async def list_scenarios() -> list[dict[str, Any]]:
        return [
            {
                "key": key,
                "label": val["label"],
                "station_id": val["station_id"],
                "asset_id": val["asset_id"],
                "asset_type": val["asset_type"].value,
            }
            for key, val in SCENARIOS.items()
        ]

    @app.post("/api/simulate/{scenario_key}")
    async def simulate_scenario(scenario_key: str) -> dict[str, Any]:
        if scenario_key not in SCENARIOS:
            raise HTTPException(status_code=404, detail=f"Unknown scenario '{scenario_key}'")
        event = build_scenario_event(scenario_key, source="LIVE_SIMULATOR")
        inc = await pipeline.process_event(event)
        return inc.model_dump()

    @app.post("/api/health-check/run")
    async def trigger_health_check(
        trigger_source: str = "ANTIGRAVITY_MANUAL", event_count: int = 2
    ) -> dict[str, Any]:
        count = max(1, min(event_count, 10))
        sweep = await run_health_check_sweep(
            pipeline, store, trigger_source=trigger_source, event_count=count
        )
        return sweep.model_dump()

    @app.get("/api/stream")
    async def stream_events() -> StreamingResponse:
        queue = pipeline.subscribe()

        async def event_generator():
            try:
                yield f"data: {json.dumps({'type': 'connected'})}\n\n"
                while True:
                    try:
                        msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                        yield f"data: {json.dumps(msg)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                pipeline.unsubscribe(queue)

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    return app


app = create_app()
