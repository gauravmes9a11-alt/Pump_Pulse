from __future__ import annotations

import random
from typing import Any

from app.models import AssetType, ForecourtStation, TelemetryEvent


INDIA_STATIONS: list[dict[str, Any]] = [
    {
        "station_id": "BLR-IND-042",
        "name": "Indiranagar 100ft Mobility Hub",
        "city": "Bengaluru",
        "highway_or_zone": "100 Feet Road Urban Forecourt",
        "fuel_bays": 4,
        "ev_chargers": 3,
        "assets": [
            {"asset_id": "MPD-01", "asset_type": AssetType.FUEL_DISPENSER, "label": "E20 / XP95 MPD-01"},
            {"asset_id": "MPD-02", "asset_type": AssetType.FUEL_DISPENSER, "label": "Diesel / MS MPD-02"},
            {"asset_id": "ATG-T1", "asset_type": AssetType.ATG_TANK, "label": "Underground MS-E20 Tank 1"},
            {"asset_id": "EV-DC-01", "asset_type": AssetType.EV_CHARGER, "label": "120kW CCS2 Dual Gun"},
        ],
    },
    {
        "station_id": "MUM-WEH-108",
        "name": "Bandra-Kurla Express Highway Plaza",
        "city": "Mumbai",
        "highway_or_zone": "Western Express Highway",
        "fuel_bays": 6,
        "ev_chargers": 4,
        "assets": [
            {"asset_id": "MPD-03", "asset_type": AssetType.FUEL_DISPENSER, "label": "High-Speed Diesel MPD-03"},
            {"asset_id": "ATG-T2", "asset_type": AssetType.ATG_TANK, "label": "Underground E20 Tank 2"},
            {"asset_id": "EV-DC-02", "asset_type": AssetType.EV_CHARGER, "label": "180kW Liquid-Cooled CCS2"},
        ],
    },
    {
        "station_id": "DEL-NH48-019",
        "name": "Gurugram NH-48 EV & Fuel Superhub",
        "city": "Delhi NCR",
        "highway_or_zone": "NH-48 Delhi-Jaipur Corridor",
        "fuel_bays": 8,
        "ev_chargers": 6,
        "assets": [
            {"asset_id": "MPD-05", "asset_type": AssetType.FUEL_DISPENSER, "label": "CNG / Petrol MPD-05"},
            {"asset_id": "EV-DC-04", "asset_type": AssetType.EV_CHARGER, "label": "60kW Fleet Fast Charger"},
        ],
    },
    {
        "station_id": "PUN-EXP-073",
        "name": "Lonavala Expressway Waypoint",
        "city": "Pune",
        "highway_or_zone": "Mumbai-Pune Expressway KM 54",
        "fuel_bays": 6,
        "ev_chargers": 4,
        "assets": [
            {"asset_id": "MPD-04", "asset_type": AssetType.FUEL_DISPENSER, "label": "XP100 / Petrol MPD-04"},
            {"asset_id": "EV-DC-03", "asset_type": AssetType.EV_CHARGER, "label": "120kW Highway CCS2"},
        ],
    },
]


SCENARIOS: dict[str, dict[str, Any]] = {
    "vapor_lock": {
        "label": "Fuel Vapor Lock & Flow Drop",
        "station_id": "BLR-IND-042",
        "asset_id": "MPD-02",
        "asset_type": AssetType.FUEL_DISPENSER,
        "metrics": {
            "flow_rate_lpm": 11.4,
            "line_pressure_bar": 1.3,
            "ambient_temp_c": 41.2,
            "sump_vapor_ppm": 25,
        },
        "raw_logs": [
            "WARN MPD-02 nozzle_2 flow dropped from 38.5 LPM to 11.4 LPM",
            "WARN STP-01 differential pressure drop 0.78 bar across inline strainer",
        ],
        "sop_hint": "SOP-FUEL-001",
    },
    "ccs2_overheat": {
        "label": "EV 120kW CCS2 Connector Overheat",
        "station_id": "DEL-NH48-019",
        "asset_id": "EV-DC-04",
        "asset_type": AssetType.EV_CHARGER,
        "metrics": {
            "connector_temp_c": 84.6,
            "output_kw": 34.0,
            "rated_kw": 120.0,
            "ambient_temp_c": 43.0,
        },
        "raw_logs": [
            "OCPP StatusNotification: Faulted | vendorErrorCode=HighTemperature",
            "Thermal derating active on Gun-A: output capped at 28% due to dust-clogged intake",
        ],
        "sop_hint": "SOP-EV-004",
    },
    "hydrocarbon_leak": {
        "label": "Safety-Critical Sump Vapor / Fuel Leak (HITL Escalation)",
        "station_id": "MUM-WEH-108",
        "asset_id": "MPD-03",
        "asset_type": AssetType.FUEL_DISPENSER,
        "metrics": {
            "sump_vapor_ppm": 680,
            "line_pressure_bar": 0.4,
            "flow_rate_lpm": 0.0,
        },
        "raw_logs": [
            "CRITICAL PESO-LEL sump vapor sensor exceeded 450 ppm threshold (680 ppm)",
            "ALERT Line pressure decay detected post-nozzle shutoff; ESD interlock armed",
        ],
        "photo_caption": "Wet hydrocarbon sheen visible near shear valve flexible coupling",
        "sop_hint": "SOP-FUEL-002",
    },
    "imd_ground_fault": {
        "label": "Safety-Critical EV IMD Ground Fault (HITL Escalation)",
        "station_id": "PUN-EXP-073",
        "asset_id": "EV-DC-03",
        "asset_type": AssetType.EV_CHARGER,
        "metrics": {
            "isolation_resistance_kohm": 42.0,
            "dc_bus_voltage_v": 780,
            "ambient_humidity_pct": 94,
        },
        "raw_logs": [
            "OCPP Boot/Fault: GroundFailure | IMD resistance dropped to 42 kOhm (<100 kOhm limit)",
            "DC contactor locked open during monsoon rain burst",
        ],
        "sop_hint": "SOP-EV-005",
    },
    "atg_water_ingress": {
        "label": "Underground E20 Tank Water Ingress",
        "station_id": "MUM-WEH-108",
        "asset_id": "ATG-T2",
        "asset_type": AssetType.ATG_TANK,
        "metrics": {
            "water_level_mm": 24.5,
            "fuel_volume_liters": 18420,
            "tank_temp_c": 29.1,
        },
        "raw_logs": [
            "WARN ATG-T2 magnetostrictive float detected 24.5mm bottom water (>15mm E20 threshold)",
            "INFO Monsoon manhole sump moisture sensor elevated",
        ],
        "sop_hint": "SOP-ATG-003",
    },
    "ambiguous_drift": {
        "label": "Low-Confidence Sensor Drift (HITL Guardrail)",
        "station_id": "BLR-IND-042",
        "asset_id": "MPD-01",
        "asset_type": AssetType.FUEL_DISPENSER,
        "metrics": {
            "flow_rate_lpm": 26.2,
            "pulser_jitter_pct": 3.4,
            "line_pressure_bar": 2.1,
            "simulated_confidence": 0.64,
        },
        "raw_logs": [
            "INFO MPD-01 pulser quadrature variance 3.4% across 2 transactions",
            "WARN Intermittent pressure ripple without active POS error code",
        ],
    },
    "noisy_chatter": {
        "label": "Noisy RS485 Telemetry Chatter (Auto-Suppressed)",
        "station_id": "DEL-NH48-019",
        "asset_id": "MPD-05",
        "asset_type": AssetType.FUEL_DISPENSER,
        "metrics": {
            "rs485_retry_count": 1,
            "flow_rate_lpm": 39.2,
            "noise_burst": True,
        },
        "raw_logs": [
            "DEBUG RS485 checksum retry #1 recovered in 120ms",
            "DEBUG Nozzle holster bounce < 250ms ignored by POS",
        ],
        "sop_hint": "SOP-NOISE-006",
    },
}


def build_scenario_event(scenario_key: str, source: str = "SIMULATOR_PANEL") -> TelemetryEvent:
    if scenario_key not in SCENARIOS:
        scenario_key = "vapor_lock"
    tpl = SCENARIOS[scenario_key]
    station = next(s for s in INDIA_STATIONS if s["station_id"] == tpl["station_id"])
    return TelemetryEvent(
        station_id=station["station_id"],
        station_name=station["name"],
        city=station["city"],
        asset_id=tpl["asset_id"],
        asset_type=tpl["asset_type"],
        raw_logs=list(tpl["raw_logs"]),
        metrics=dict(tpl["metrics"]),
        photo_caption=tpl.get("photo_caption"),
        sop_hint=tpl.get("sop_hint"),
        source=source,
    )


def generate_random_forecourt_batch(count: int = 3) -> list[TelemetryEvent]:
    keys = list(SCENARIOS.keys())
    weights = [0.22, 0.22, 0.08, 0.08, 0.12, 0.10, 0.18]
    chosen = random.choices(keys, weights=weights, k=count)
    return [build_scenario_event(k, source="ANTIGRAVITY_SWEEP") for k in chosen]


def list_station_summaries(incidents: list[Any]) -> list[ForecourtStation]:
    summaries: list[ForecourtStation] = []
    for st in INDIA_STATIONS:
        st_incidents = [
            inc
            for inc in incidents
            if inc.telemetry.station_id == st["station_id"]
            and inc.status.value in ("OPEN", "AWAITING_SUPERVISOR", "DISPATCHED")
        ]
        has_critical = any(
            inc.classification.is_safety_critical or inc.classification.severity.value == "CRITICAL"
            for inc in st_incidents
        )
        health = "CRITICAL" if has_critical else ("ATTENTION" if st_incidents else "HEALTHY")
        summaries.append(
            ForecourtStation(
                station_id=st["station_id"],
                name=st["name"],
                city=st["city"],
                highway_or_zone=st["highway_or_zone"],
                fuel_bays=st["fuel_bays"],
                ev_chargers=st["ev_chargers"],
                health_status=health,
                open_incidents=len(st_incidents),
                assets=[
                    {
                        "asset_id": a["asset_id"],
                        "asset_type": a["asset_type"].value,
                        "label": a["label"],
                    }
                    for a in st["assets"]
                ],
            )
        )
    return summaries
