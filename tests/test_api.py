from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        local_store_path=str(tmp_path / "api_store.json"),
        enable_background_health_checks=False,
        gemini_api_key="",
        google_cloud_project="",
    )
    app = create_app(settings)
    return TestClient(app)


def test_healthz_and_overview_seed(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        hz = client.get("/healthz")
        assert hz.status_code == 200
        assert hz.json()["status"] == "ok"

        ov = client.get("/api/overview")
        assert ov.status_code == 200
        data = ov.json()
        assert data["metrics"]["total_events_triaged"] == 3
        assert len(data["stations"]) == 4


def test_simulate_and_health_check_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        sim = client.post("/api/simulate/imd_ground_fault")
        assert sim.status_code == 200
        inc = sim.json()
        assert inc["classification"]["is_safety_critical"] is True
        assert inc["status"] == "AWAITING_SUPERVISOR"

        sweep = client.post("/api/health-check/run?event_count=2")
        assert sweep.status_code == 200
        sw_data = sweep.json()
        assert sw_data["events_ingested"] == 2
        assert sw_data["stations_scanned"] == 4


def test_multimodal_upload_endpoint(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        resp = client.post(
            "/api/triage/upload",
            data={
                "station_id": "BLR-IND-042",
                "asset_id": "MPD-02",
                "asset_type": "FUEL_DISPENSER",
                "raw_logs": "WARN nozzle flow drop to 10.5 LPM",
                "metrics_json": '{"flow_rate_lpm": 10.5, "line_pressure_bar": 1.1}',
                "photo_caption": "Minor vapor bubble at sight glass",
            },
            files={"photo": ("dispenser.jpg", b"fake-jpeg-bytes", "image/jpeg")},
        )
        assert resp.status_code == 200
        body = resp.json()
        # Photo presence routes diagnosis to Gemini 4 Neon
        assert body["diagnosis"]["model_used"] == "gemini-4-neon"
        assert body["telemetry"]["photo_base64"] is not None
