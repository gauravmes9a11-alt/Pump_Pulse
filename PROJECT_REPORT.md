# PumpPulse AI — Project Report

**Track:** Gemini 4 Sprints • AI for India  
**Domain:** Autonomous Operations & Anomaly-Triage Agent for India's Fuel and EV Forecourts  
**Repository:** https://github.com/gauravmes9a11-alt/Pump_Pulse

---

## 1. Executive Summary

Indian fuel stations and highway EV charging plazas generate continuous streams of dispenser controller logs, Automatic Tank Gauge (ATG) readings, OCPP 2.0.1 charger events, and vapor/safety alarms. Today, station supervisors and central operations teams face two compounding bottlenecks:

1. **Noisy Telemetry:** Transient RS485 checksum retries, nozzle holster bounces, and minor sensor jitter flood monitoring queues, forcing slow manual log inspection.
2. **Costly Downtime:** Delayed fault triage leaves fuel dispensers (`MPD`) and 60–180 kW CCS2 EV fast chargers offline during peak traffic, stalling station throughput and increasing safety exposure.

**PumpPulse AI** solves this with a sub-second, confidence-gated autonomous triage pipeline that ingests multimodal forecourt signals, classifies severity and safety criticality in a single forward pass via the **Gemini Decisions API (`gemini-decision-1`)**, generates SOP-grounded root-cause remediation via **Gemini 4 Hydrogen** (`gemini-4-hydrogen`) and **Gemini 4 Neon** (`gemini-4-neon`), and dispatches technician work orders—while enforcing a strict **Human-in-the-Loop (HITL) Guardrail** for safety-critical or low-confidence anomalies.

---

## 2. System Workflow: Sub-Second Triage to Work Order

```text
[01 Ingest] ──▶ [02 Classify] ──▶ [03 Diagnose] ──▶ [04 Dispatch]
Telemetry,       Gemini Decisions   Gemini 4          Auto Work-Order
Photos & SOPs    API (gemini-       Hydrogen / Neon   or HITL Supervisor
                 decision-1)                          Escalation
```

### Stage 01 — Ingest
- **Inputs:** Structured JSON metrics (`flow_rate_lpm`, `line_pressure_bar`, `sump_vapor_ppm`, `water_level_mm`, `connector_temp_c`, `isolation_resistance_kohm`), raw controller/OCPP logs, optional inspection photos (base64/multipart upload), and station SOP context.
- **API Endpoints:** `POST /api/triage` (JSON telemetry) and `POST /api/triage/upload` (multipart telemetry + image).

### Stage 02 — Classify (Gemini Decisions API)
- Calls `POST /v1beta/decisions` powered by **`gemini-decision-1`**, evaluating 6 closed-set questions in one low-latency pass with zero output token overhead:
  - `is_safety_critical` (`noul` — binary probability + confidence)
  - `is_noisy_false_positive` (`noul`)
  - `requires_deep_reasoning` (`noul`)
  - `severity` (`choice`: `CRITICAL`, `HIGH`, `MODERATE`, `LOW`, `NOISE`)
  - `fault_category` (`choice`: 7 forecourt fault classes)
  - `urgency` (`score`: 0–4 ordered rubric scaled to 0–10)
- Computes `overall_confidence` as the minimum confidence across critical routing gates (`is_safety_critical`, `severity`, `fault_category`).

### Stage 03 — Diagnose (Gemini 4 Hydrogen + Gemini 4 Neon)
- **Tiered Model Routing:**
  - **`gemini-4-hydrogen` (Fast Execution):** Handles clear, high-confidence operational faults and transient noise confirmation for rapid work-order generation.
  - **`gemini-4-neon` (Multi-Step Reasoning):** Automatically invoked when `requires_deep_reasoning=True`, `is_safety_critical=True`, `overall_confidence < 0.82`, or an inspection photo is attached.
- **SOP Grounding:** Grounds every root-cause summary, reasoning trace, remediation checklist, parts list, and fix-time estimate in Indian regulatory & operational SOPs (`sops/forecourt_sops.json`).

### Stage 04 — Dispatch & Human-in-the-Loop Guardrail
- **Noise Suppression (`SUPPRESSED_NOISE`):** Transient RS485/holster chatter is suppressed from technician queues to eliminate alert fatigue.
- **Autonomous Work Order (`AUTO_WORK_ORDER`):** Non-safety faults with `overall_confidence >= 0.82` immediately create a PESO-certified or EV High-Voltage field work order (`WO-*`).
- **Human-in-the-Loop Escalation (`ESCALATED_SUPERVISOR`):** Any safety-critical hazard (`HYDROCARBON_LEAK_OR_ESD`, `IMD_GROUND_FAULT`) or low-confidence anomaly (`< 0.82`) pauses autonomous dispatch (`AWAITING_SUPERVISOR`) until a station supervisor approves, resolves onsite, or marks false positive via `POST /api/incidents/{incident_id}/review`.

---

## 3. Production Architecture & Tech Stack

| Layer | Technology / Model | Role in PumpPulse AI |
| :--- | :--- | :--- |
| **Fast Decision Gate** | Gemini Decisions API (`gemini-decision-1`) | Single-pass `noul`/`choice`/`score` triage with calibrated confidence scores |
| **Reasoning & Execution** | Gemini 4 Neon (`gemini-4-neon`) & Hydrogen (`gemini-4-hydrogen`) | Tiered fast remediation vs. multimodal root-cause diagnosis |
| **Autonomous Scheduling** | Google Antigravity (`POST /api/health-check/run`) | Periodic forecourt sweeps across Bengaluru, Mumbai, Delhi NCR & Pune hubs |
| **Backend & Streaming** | Python 3.11, FastAPI, Uvicorn, SSE (`/api/stream`) | REST API, multipart photo ingest, real-time Server-Sent Events |
| **Persistence** | Cloud Firestore + Local JSON fallback (`app/storage.py`) | Stores incidents, work orders, and health-check sweep logs |
| **Deployment** | Docker, Google Cloud Run (`deploy/`), Vercel (`vercel.json` → `docs/`) | Containerized cloud service + standalone browser web app |

---

## 4. Indian Forecourt SOP & Fault Coverage

| SOP ID | Domain | Fault Category | Safety Critical | Regulatory Reference |
| :--- | :--- | :--- | :--- | :--- |
| `SOP-FUEL-001` | Fuel Dispenser | `VAPOR_LOCK_OR_FLOW_DROP` | No | OISD-STD-244 / PESO §4.2 |
| `SOP-FUEL-002` | Fuel Dispenser | `HYDROCARBON_LEAK_OR_ESD` | **Yes** | PESO Petroleum Rules 2002 §116 |
| `SOP-ATG-003` | ATG Tank | `ATG_WATER_INGRESS` | No | OISD-STD-225 Tank Integrity |
| `SOP-EV-004` | EV Charger | `CCS2_CONNECTOR_OVERHEAT` | No | IS 17017-23 / OCPP 2.0.1 |
| `SOP-EV-005` | EV Charger | `IMD_GROUND_FAULT` | **Yes** | CEA EV Safety Reg 2023 / IEC 61851-23 |
| `SOP-NOISE-006` | Telemetry | `TRANSIENT_LOG_SPIKE` | No | PumpPulse Telemetry Hygiene §2.1 |

---

## 5. Repository Structure

```text
Pump_Pulse/
├── app/
│   ├── config.py          # Environment settings & confidence guardrail threshold
│   ├── gemini_client.py   # Gemini Decisions API + Gemini 4 Hydrogen/Neon client
│   ├── health_check.py    # Scheduled Antigravity forecourt sweep runner
│   ├── main.py            # FastAPI endpoints, SSE stream, static dashboard host
│   ├── models.py          # Pydantic schemas for telemetry, triage, diagnosis, work orders
│   ├── pipeline.py        # 4-stage pipeline + HITL supervisor guardrail
│   ├── simulator.py       # 4 Indian Mobility Hubs & 7 realistic fault/noise scenarios
│   └── storage.py         # Firestore repository with automatic local JSON fallback
├── static/                # FastAPI-served live incident dashboard
├── docs/                  # Standalone Vercel website + downloadable PDF report
├── sops/                  # Indian fuel & EV forecourt SOP catalog
├── deploy/                # Cloud Run + Firestore scripts (deploy.ps1, deploy.sh, cloudbuild.yaml)
├── tests/                 # Automated pytest suite (pipeline, API, simulator)
├── Dockerfile             # Production container targeting Cloud Run PORT=8080
├── vercel.json            # Vercel standalone static site configuration (outputDirectory: docs)
├── PROJECT_REPORT.md      # Full project report
└── README.md              # Setup and deployment guide
```

---

## 6. Verification & Test Results

- **Automated Test Suite (`python -m pytest -v`):** **9/9 tests passed** (`tests/test_pipeline.py`, `tests/test_api.py`, `tests/test_simulator.py`), verifying:
  - Auto-dispatch of `VAPOR_LOCK_OR_FLOW_DROP` via `gemini-4-hydrogen`
  - HITL escalation and `gemini-4-neon` routing for safety-critical `HYDROCARBON_LEAK_OR_ESD` and `IMD_GROUND_FAULT`, plus supervisor approval transition
  - Guardrail escalation on low-confidence (`0.64 < 0.82`) telemetry drift
  - Auto-suppression of transient RS485 log chatter
  - Multimodal photo upload routing to `gemini-4-neon`
  - Antigravity health-check sweep endpoint (`/api/health-check/run`)
- **Live Server Probe:** Verified `GET /healthz` (`200 OK`), `GET /` (`200 OK`), and `GET /api/overview` on Uvicorn.

---

## 7. Running & Deploying

### Option A — Standalone Website (Vercel)
The `docs/` directory contains a zero-backend standalone browser version of the PumpPulse AI dashboard configured via `vercel.json` (`outputDirectory: "docs"`). Import `gauravmes9a11-alt/Pump_Pulse` in Vercel and click **Deploy** to run full 4-stage simulation, multimodal photo inspection, HITL supervisor approvals, `localStorage` persistence, and optional direct browser-side `GEMINI_API_KEY` calls.

### Option B — Local Container / Python Server
```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8080
```

### Option C — Google Cloud Run + Firestore
```bash
export PROJECT_ID="your-gcp-project-id"
export REGION="asia-south1"
export GEMINI_API_KEY="your-gemini-api-key"
./deploy/deploy.sh
```
