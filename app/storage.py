from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Optional

from app.config import Settings
from app.models import HealthCheckSweepResult, IncidentRecord, WorkOrder


class IncidentStore:
    """Persistence facade supporting Cloud Firestore with local JSON fallback."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._lock = threading.RLock()
        self._firestore_db = None
        self._backend_name = "LOCAL_JSON"
        self._local_path = Path(settings.local_store_path)
        self._local_path.parent.mkdir(parents=True, exist_ok=True)

        if settings.firestore_enabled:
            try:
                from google.cloud import firestore  # type: ignore

                self._firestore_db = firestore.Client(project=settings.google_cloud_project)
                self._backend_name = "FIRESTORE"
            except Exception:
                # Gracefully degrade to local JSON store if ADC/SDK isn't available locally
                self._firestore_db = None
                self._backend_name = "LOCAL_JSON"

        if self._firestore_db is None and not self._local_path.exists():
            self._write_local({"incidents": {}, "work_orders": {}, "sweeps": []})

    @property
    def backend_name(self) -> str:
        return self._backend_name

    def _prefix(self, name: str) -> str:
        return f"{self._settings.firestore_collection_prefix}_{name}"

    def _read_local(self) -> dict:
        with self._lock:
            if not self._local_path.exists():
                return {"incidents": {}, "work_orders": {}, "sweeps": []}
            return json.loads(self._local_path.read_text(encoding="utf-8"))

    def _write_local(self, payload: dict) -> None:
        with self._lock:
            tmp = self._local_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            tmp.replace(self._local_path)

    # --- Incidents ---

    def save_incident(self, incident: IncidentRecord) -> IncidentRecord:
        data = incident.model_dump()
        if self._firestore_db is not None:
            self._firestore_db.collection(self._prefix("incidents")).document(
                incident.incident_id
            ).set(data)
            return incident

        with self._lock:
            db = self._read_local()
            db["incidents"][incident.incident_id] = data
            self._write_local(db)
        return incident

    def get_incident(self, incident_id: str) -> Optional[IncidentRecord]:
        if self._firestore_db is not None:
            snap = (
                self._firestore_db.collection(self._prefix("incidents"))
                .document(incident_id)
                .get()
            )
            return IncidentRecord.model_validate(snap.to_dict()) if snap.exists else None

        db = self._read_local()
        raw = db["incidents"].get(incident_id)
        return IncidentRecord.model_validate(raw) if raw else None

    def list_incidents(self, limit: int = 100) -> list[IncidentRecord]:
        if self._firestore_db is not None:
            docs = (
                self._firestore_db.collection(self._prefix("incidents"))
                .order_by("created_at", direction="DESCENDING")
                .limit(limit)
                .stream()
            )
            return [IncidentRecord.model_validate(d.to_dict()) for d in docs]

        db = self._read_local()
        items = [IncidentRecord.model_validate(v) for v in db["incidents"].values()]
        items.sort(key=lambda item: item.created_at, reverse=True)
        return items[:limit]

    # --- Work Orders ---

    def save_work_order(self, work_order: WorkOrder) -> WorkOrder:
        data = work_order.model_dump()
        if self._firestore_db is not None:
            self._firestore_db.collection(self._prefix("work_orders")).document(
                work_order.work_order_id
            ).set(data)
            return work_order

        with self._lock:
            db = self._read_local()
            db["work_orders"][work_order.work_order_id] = data
            self._write_local(db)
        return work_order

    def list_work_orders(self, limit: int = 100) -> list[WorkOrder]:
        if self._firestore_db is not None:
            docs = (
                self._firestore_db.collection(self._prefix("work_orders"))
                .order_by("created_at", direction="DESCENDING")
                .limit(limit)
                .stream()
            )
            return [WorkOrder.model_validate(d.to_dict()) for d in docs]

        db = self._read_local()
        items = [WorkOrder.model_validate(v) for v in db["work_orders"].values()]
        items.sort(key=lambda item: item.created_at, reverse=True)
        return items[:limit]

    # --- Health Check Sweeps ---

    def save_sweep(self, sweep: HealthCheckSweepResult) -> HealthCheckSweepResult:
        data = sweep.model_dump()
        if self._firestore_db is not None:
            self._firestore_db.collection(self._prefix("sweeps")).document(
                sweep.sweep_id
            ).set(data)
            return sweep

        with self._lock:
            db = self._read_local()
            db["sweeps"].insert(0, data)
            db["sweeps"] = db["sweeps"][:50]
            self._write_local(db)
        return sweep

    def list_sweeps(self, limit: int = 25) -> list[HealthCheckSweepResult]:
        if self._firestore_db is not None:
            docs = (
                self._firestore_db.collection(self._prefix("sweeps"))
                .order_by("ran_at", direction="DESCENDING")
                .limit(limit)
                .stream()
            )
            return [HealthCheckSweepResult.model_validate(d.to_dict()) for d in docs]

        db = self._read_local()
        return [HealthCheckSweepResult.model_validate(v) for v in db["sweeps"][:limit]]

    def clear_local(self) -> None:
        if self._firestore_db is None:
            self._write_local({"incidents": {}, "work_orders": {}, "sweeps": []})
