# PumpPulse AI

**Gemini 4 Sprints • AI for India**  
Autonomous operations and anomaly-triage agent for India's fuel and EV forecourts.

- **Standalone Live Website (Vercel):** Configured via [vercel.json](./vercel.json) serving [docs/](./docs)
- **Project Report (Markdown):** [PROJECT_REPORT.md](./PROJECT_REPORT.md)
- **Project Report (PDF):** [docs/PumpPulse_AI_Project_Report.pdf](./docs/PumpPulse_AI_Project_Report.pdf)

## Overview

PumpPulse AI eliminates **noisy telemetry** inspection overhead and **costly forecourt downtime** by running a sub-second, confidence-gated autonomous workflow:

1. **01 Ingest** — Live fuel dispenser / ATG tank / EV DC fast charger telemetry, inspection photos (base64/upload), and station SOPs (PESO/OISD & OCPP 2.0.1).
2. **02 Classify** — **Gemini Decisions API** (`gemini-decision-1`) evaluates closed-set safety, severity, noise, and fault-category questions in a single sub-second pass with calibrated probabilities and confidence scores.
3. **03 Diagnose** — **Gemini 4 Hydrogen** (`gemini-4-hydrogen`) generates fast remediation steps for routine/high-confidence faults, while **Gemini 4 Neon** (`gemini-4-neon`) performs deep multi-step root-cause reasoning for complex or safety-critical incidents.
4. **04 Dispatch** — **Human-in-the-Loop Guardrail**: High-confidence non-safety faults auto-dispatch a technician work order; low-confidence (`< CONFIDENCE_THRESHOLD`) or safety-critical faults escalate directly to station supervisors for approval/override.

## Architecture

- **Gemini Decisions API (`gemini-decision-1`)**: `POST /v1beta/decisions` using `noul`, `choice`, and `score` questions.
- **Gemini 4 Neon + Hydrogen (`gemini-4-neon`, `gemini-4-hydrogen`)**: Tiered fast execution + multi-step root-cause diagnostics.
- **Google Antigravity**: Scheduled autonomous health-check sweeps via `POST /api/health-check/run` (designed to pair with Antigravity `/schedule` or Cloud Scheduler).
- **Cloud Run + Firestore**: Containerized FastAPI + SSE live incident dashboard backed by Cloud Firestore (with automatic local JSON persistence fallback when running offline).

## Quick Start (Local)

```bash
# 1. Optional: copy and configure environment variables
cp .env.example .env

# 2. Install dependencies (if not already installed)
python -m pip install -r requirements.txt

# 3. Start the server
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

Open `http://localhost:8080` in your browser.

- Without `GEMINI_API_KEY`, PumpPulse AI runs in **Simulated Gemini Mode** (reproducing realistic `gemini-decision-1`, `gemini-4-hydrogen`, and `gemini-4-neon` payloads, latency, and confidence-gated HITL behavior).
- Set `GEMINI_API_KEY` to enable live calls to the Gemini Decisions API and Gemini 4 Neon/Hydrogen endpoints.
- Set `GOOGLE_CLOUD_PROJECT` (and ADC / service account) to persist incidents and work orders in **Cloud Firestore**; otherwise it automatically uses `data/pumppulse_store.json`.

## Running Tests

```bash
python -m pytest -v
```

## Deploying Standalone Website to Vercel

1. Go to [vercel.com/new](https://vercel.com/new) and import `gauravmes9a11-alt/Pump_Pulse`.
2. Vercel automatically reads [vercel.json](./vercel.json) (`outputDirectory: "docs"`, no build step required).
3. Click **Deploy** — your standalone PumpPulse AI dashboard and downloadable PDF project report will go live immediately.

## Deploying Backend to Cloud Run + Firestore

### Using Bash
```bash
export PROJECT_ID="your-gcp-project-id"
export REGION="asia-south1"
export GEMINI_API_KEY="your-gemini-api-key"
./deploy/deploy.sh
```

### Using PowerShell
```powershell
$env:PROJECT_ID = "your-gcp-project-id"
$env:REGION = "asia-south1"
$env:GEMINI_API_KEY = "your-gemini-api-key"
.\deploy\deploy.ps1
```

## Google Antigravity Scheduled Health Checks

To wire autonomous periodic sweeps from Google Antigravity, trigger `/schedule` against your deployed Cloud Run URL:

```text
Every 5 minutes, POST https://<your-cloud-run-url>/api/health-check/run and summarize any newly escalated supervisor incidents.
```
