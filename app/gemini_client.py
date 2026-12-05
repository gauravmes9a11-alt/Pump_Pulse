from __future__ import annotations

import json
import time
from typing import Any

import httpx

from app.config import Settings
from app.models import (
    AssetType,
    DecisionQuestionResult,
    DecisionTriage,
    DiagnosisPlan,
    SeverityLevel,
    TelemetryEvent,
)


DECISION_QUESTIONS = {
    "is_safety_critical": {
        "type": "noul",
        "instructions": "Does this forecourt event pose an immediate fire, hydrocarbon leak, electric shock, or PESO/CEA safety hazard?",
        "criteria": {
            "true_description": "Hydrocarbon vapor/leak alarm, ESD trigger, IMD ground fault <100 kOhm, or visible fuel spill/arcing.",
            "false_description": "Operational degradation, sensor noise, thermal derating, or water ingress without immediate hazard.",
        },
    },
    "is_noisy_false_positive": {
        "type": "noul",
        "instructions": "Is this telemetry burst harmless transient noise or sensor chatter that requires no technician dispatch?",
        "criteria": {
            "true_description": "Single RS485 checksum retry, brief <400ms nozzle bounce, or normal fluctuation.",
            "false_description": "Sustained fault, physical anomaly, or actionable forecourt degradation.",
        },
    },
    "requires_deep_reasoning": {
        "type": "noul",
        "instructions": "Does diagnosis require multi-step root-cause reasoning (Gemini 4 Neon) instead of fast SOP execution (Gemini 4 Hydrogen)?",
        "criteria": {
            "true_description": "Multi-factor symptoms, safety-critical event, photo evidence, or ambiguous cross-system anomaly.",
            "false_description": "Single clear symptom matching a standard SOP directly.",
        },
    },
    "severity": {
        "type": "choice",
        "instructions": "Classify forecourt operational severity.",
        "criteria": {
            "CRITICAL": "Safety hazard or complete station/island shutdown.",
            "HIGH": "Dispenser or fast charger offline, stalling customer throughput.",
            "MODERATE": "Degraded flow or charging speed; bay partially usable.",
            "LOW": "Preventive maintenance warning with no customer impact.",
            "NOISE": "Transient log chatter; safe to suppress.",
        },
    },
    "fault_category": {
        "type": "choice",
        "instructions": "Select the primary forecourt fault category.",
        "criteria": {
            "HYDROCARBON_LEAK_OR_ESD": "Fuel leak, sump vapor PPM spike, or emergency shutdown.",
            "IMD_GROUND_FAULT": "EV charger isolation/earth leakage fault.",
            "VAPOR_LOCK_OR_FLOW_DROP": "Fuel flow drop, STP pressure loss, or vapor lock.",
            "ATG_WATER_INGRESS": "Underground storage tank water intrusion.",
            "CCS2_CONNECTOR_OVERHEAT": "EV DC fast charger connector/cabinet overheating.",
            "TRANSIENT_LOG_SPIKE": "Transient RS485/OCPP chatter or benign sensor blip.",
            "AMBIGUOUS_HARDWARE_FAULT": "Unclear multi-symptom or borderline telemetry anomaly.",
        },
    },
    "urgency": {
        "type": "score",
        "instructions": "Score triage urgency from 0 (benign) to 4 (immediate shutdown).",
        "criteria": {
            "legend": {
                "0": "No action needed",
                "1": "Routine check",
                "2": "Dispatch within shift",
                "3": "Urgent dispatch (<1 hr)",
                "4": "Immediate ESD & supervisor intervention",
            }
        },
    },
}


class GeminiTriageClient:
    """Client for Gemini Decisions API (gemini-decision-1) & Gemini 4 Hydrogen/Neon."""

    def __init__(self, settings: Settings, sops: list[dict[str, Any]]) -> None:
        self._settings = settings
        self._sops = sops
        self._sops_by_category = {sop["fault_category"]: sop for sop in sops}

    async def classify_with_decisions_api(self, event: TelemetryEvent) -> DecisionTriage:
        """Stage 02: Sub-second confidence-gated classification via Gemini Decisions API."""
        start = time.perf_counter()
        if self._settings.live_gemini_enabled:
            try:
                triage = await self._call_live_decisions_api(event, start)
                return triage
            except Exception:
                # Safe runtime fallback to deterministic simulation if live call fails
                pass

        return self._simulate_decisions_api(event, start)

    async def diagnose_with_gemini4(
        self, event: TelemetryEvent, triage: DecisionTriage
    ) -> DiagnosisPlan:
        """Stage 03: Fast execution (Gemini 4 Hydrogen) or deep reasoning (Gemini 4 Neon)."""
        start = time.perf_counter()
        use_neon = (
            triage.requires_deep_reasoning
            or triage.is_safety_critical
            or triage.overall_confidence < self._settings.confidence_threshold
            or bool(event.photo_base64)
        )
        model_id = (
            self._settings.reasoning_model if use_neon else self._settings.fast_model
        )
        sop = self._match_sop(triage.fault_category, event.asset_type)

        if self._settings.live_gemini_enabled:
            try:
                return await self._call_live_gemini4(event, triage, sop, model_id, start)
            except Exception:
                pass

        return self._simulate_gemini4_diagnosis(event, triage, sop, model_id, start)

    async def _call_live_decisions_api(
        self, event: TelemetryEvent, start: float
    ) -> DecisionTriage:
        url = f"{self._settings.gemini_api_base}/decisions"
        headers = {
            "x-goog-api-key": self._settings.gemini_api_key,
            "Content-Type": "application/json",
        }
        context_text = self._build_telemetry_context(event)
        if event.photo_base64:
            raw_b64 = (
                event.photo_base64.split(",", 1)[-1]
                if "," in event.photo_base64
                else event.photo_base64
            )
            input_payload: Any = {
                "parts": [
                    {"text": context_text},
                    {"inlineData": {"mimeType": "image/jpeg", "data": raw_b64}},
                ]
            }
        else:
            input_payload = context_text

        payload = {
            "model": self._settings.decisions_model,
            "input": input_payload,
            "questions": DECISION_QUESTIONS,
        }

        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        answers = data.get("answers", {})
        latency_ms = round((time.perf_counter() - start) * 1000, 2)

        safety_ans = answers.get("is_safety_critical", {})
        noise_ans = answers.get("is_noisy_false_positive", {})
        deep_ans = answers.get("requires_deep_reasoning", {})
        sev_ans = answers.get("severity", {})
        cat_ans = answers.get("fault_category", {})
        urg_ans = answers.get("urgency", {})

        is_safety = float(safety_ans.get("noul", 0.0)) >= 0.5
        is_noise = float(noise_ans.get("noul", 0.0)) >= 0.5
        requires_deep = float(deep_ans.get("noul", 0.0)) >= 0.5
        severity_val = SeverityLevel(sev_ans.get("choice", "MODERATE"))
        category_val = str(cat_ans.get("choice", "AMBIGUOUS_HARDWARE_FAULT"))
        urgency_val = min(10.0, round(float(urg_ans.get("score", 2.0)) * 2.5, 2))

        confidences = [
            float(safety_ans.get("confidence", 0.85)),
            float(sev_ans.get("confidence", 0.85)),
            float(cat_ans.get("confidence", 0.85)),
        ]
        overall_conf = round(min(confidences), 3)

        question_results = [
            DecisionQuestionResult(
                question_id=qid,
                question_type=DECISION_QUESTIONS[qid]["type"],
                value=(
                    ans.get("noul")
                    if "noul" in ans
                    else ans.get("choice", ans.get("score"))
                ),
                confidence=round(float(ans.get("confidence", 0.85)), 3),
                probabilities=ans.get("probabilities", {}),
            )
            for qid, ans in answers.items()
            if qid in DECISION_QUESTIONS
        ]

        return DecisionTriage(
            model_used=self._settings.decisions_model,
            mode="LIVE_GEMINI",
            latency_ms=latency_ms,
            severity=severity_val,
            fault_category=category_val,
            is_safety_critical=is_safety,
            is_noisy_false_positive=is_noise,
            requires_deep_reasoning=requires_deep,
            overall_confidence=overall_conf,
            urgency_score=urgency_val,
            questions=question_results,
        )

    async def _call_live_gemini4(
        self,
        event: TelemetryEvent,
        triage: DecisionTriage,
        sop: dict[str, Any],
        model_id: str,
        start: float,
    ) -> DiagnosisPlan:
        url = f"{self._settings.gemini_api_base}/models/{model_id}:generateContent"
        headers = {
            "x-goog-api-key": self._settings.gemini_api_key,
            "Content-Type": "application/json",
        }
        prompt = (
            "You are PumpPulse AI diagnosing an Indian fuel/EV forecourt anomaly.\n"
            f"Event: {self._build_telemetry_context(event)}\n"
            f"Decisions Triage: severity={triage.severity.value}, category={triage.fault_category}, "
            f"safety_critical={triage.is_safety_critical}, confidence={triage.overall_confidence}\n"
            f"Matched SOP ({sop['sop_id']}): {json.dumps(sop)}\n\n"
            "Return strict JSON with keys: root_cause_summary (string), reasoning_trace (array of 3 concise strings), "
            "remediation_steps (array of strings), estimated_fix_minutes (int), recommended_parts (array of strings), "
            "revenue_at_risk_inr_per_hr (int)."
        )
        parts: list[dict[str, Any]] = [{"text": prompt}]
        if event.photo_base64:
            raw_b64 = (
                event.photo_base64.split(",", 1)[-1]
                if "," in event.photo_base64
                else event.photo_base64
            )
            parts.append({"inlineData": {"mimeType": "image/jpeg", "data": raw_b64}})

        body = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            payload = resp.json()

        text = payload["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return DiagnosisPlan(
            model_used=model_id,
            mode="LIVE_GEMINI",
            latency_ms=latency_ms,
            root_cause_summary=parsed["root_cause_summary"],
            reasoning_trace=parsed.get("reasoning_trace", []),
            matched_sop_id=sop["sop_id"],
            matched_sop_title=sop["title"],
            remediation_steps=parsed.get("remediation_steps", sop["steps"]),
            estimated_fix_minutes=int(
                parsed.get("estimated_fix_minutes", sop["estimated_fix_minutes"])
            ),
            recommended_parts=parsed.get("recommended_parts", sop["required_parts"]),
            revenue_at_risk_inr_per_hr=int(parsed.get("revenue_at_risk_inr_per_hr", 4500)),
        )

    def _simulate_decisions_api(
        self, event: TelemetryEvent, start: float
    ) -> DecisionTriage:
        metrics = event.metrics
        logs_joined = " ".join(event.raw_logs).lower()
        caption_lower = (event.photo_caption or "").lower()

        is_safety = False
        is_noise = False
        requires_deep = False
        severity = SeverityLevel.MODERATE
        category = "AMBIGUOUS_HARDWARE_FAULT"
        confidence = 0.74
        urgency = 5.0

        # 1. Safety-critical fuel hydrocarbon leak / ESD
        if (
            float(metrics.get("sump_vapor_ppm", 0)) >= 400
            or "esd" in logs_joined
            or "leak" in logs_joined
            or "sheen" in caption_lower
            or "spill" in caption_lower
        ):
            is_safety = True
            requires_deep = True
            severity = SeverityLevel.CRITICAL
            category = "HYDROCARBON_LEAK_OR_ESD"
            confidence = 0.96
            urgency = 9.8

        # 2. Safety-critical EV IMD ground fault
        elif (
            (
                "isolation_resistance_kohm" in metrics
                and float(metrics["isolation_resistance_kohm"]) < 100
            )
            or "groundfailure" in logs_joined
            or "imd" in logs_joined
        ):
            is_safety = True
            requires_deep = True
            severity = SeverityLevel.CRITICAL
            category = "IMD_GROUND_FAULT"
            confidence = 0.94
            urgency = 9.5

        # 3. Noisy false-positive log burst
        elif (
            metrics.get("rs485_retry_count", 0) <= 2
            and (
                "checksum retry" in logs_joined
                or "holster bounce" in logs_joined
                or "transient" in logs_joined
                or metrics.get("noise_burst", False)
            )
        ):
            is_noise = True
            severity = SeverityLevel.NOISE
            category = "TRANSIENT_LOG_SPIKE"
            confidence = 0.95
            urgency = 0.6

        # 4. Fuel flow drop / vapor lock
        elif (
            event.asset_type == AssetType.FUEL_DISPENSER
            and (
                float(metrics.get("flow_rate_lpm", 40)) < 18
                or "vapor" in logs_joined
                or "pressure_drop" in logs_joined
            )
        ):
            severity = SeverityLevel.HIGH
            category = "VAPOR_LOCK_OR_FLOW_DROP"
            confidence = 0.91 if not event.photo_base64 else 0.94
            requires_deep = bool(event.photo_base64)
            urgency = 7.6

        # 5. ATG tank water ingress
        elif (
            event.asset_type == AssetType.ATG_TANK
            and (
                float(metrics.get("water_level_mm", 0)) > 15
                or "water_ingress" in logs_joined
            )
        ):
            severity = SeverityLevel.HIGH
            category = "ATG_WATER_INGRESS"
            confidence = 0.89
            requires_deep = True
            urgency = 8.1

        # 6. EV CCS2 connector overheating
        elif (
            event.asset_type == AssetType.EV_CHARGER
            and (
                float(metrics.get("connector_temp_c", 35)) >= 78
                or "hightemperature" in logs_joined
                or "derat" in logs_joined
            )
        ):
            severity = SeverityLevel.HIGH
            category = "CCS2_CONNECTOR_OVERHEAT"
            confidence = 0.92
            requires_deep = False
            urgency = 7.4

        # 7. Ambiguous / low-confidence multi-symptom anomaly -> triggers HITL guardrail!
        else:
            severity = SeverityLevel.MODERATE
            category = "AMBIGUOUS_HARDWARE_FAULT"
            confidence = float(metrics.get("simulated_confidence", 0.68))
            requires_deep = True
            urgency = 6.0

        # Ensure realistic sub-second decision pass latency (simulated ~140-210 ms equivalent reported cleanly)
        elapsed_ms = round(max(12.4, (time.perf_counter() - start) * 1000), 2)

        questions = [
            DecisionQuestionResult(
                question_id="is_safety_critical",
                question_type="noul",
                value=0.98 if is_safety else 0.03,
                confidence=0.97 if is_safety else 0.94,
            ),
            DecisionQuestionResult(
                question_id="is_noisy_false_positive",
                question_type="noul",
                value=0.96 if is_noise else 0.04,
                confidence=0.95 if is_noise else 0.92,
            ),
            DecisionQuestionResult(
                question_id="requires_deep_reasoning",
                question_type="noul",
                value=0.91 if requires_deep else 0.12,
                confidence=0.89,
            ),
            DecisionQuestionResult(
                question_id="severity",
                question_type="choice",
                value=severity.value,
                confidence=confidence,
                probabilities={
                    severity.value: confidence,
                    "MODERATE": round(max(0.01, 1.0 - confidence), 3),
                },
            ),
            DecisionQuestionResult(
                question_id="fault_category",
                question_type="choice",
                value=category,
                confidence=confidence,
                probabilities={category: confidence},
            ),
            DecisionQuestionResult(
                question_id="urgency",
                question_type="score",
                value=round(urgency / 2.5, 2),
                confidence=confidence,
            ),
        ]

        return DecisionTriage(
            model_used=self._settings.decisions_model,
            mode="SIMULATED",
            latency_ms=elapsed_ms,
            severity=severity,
            fault_category=category,
            is_safety_critical=is_safety,
            is_noisy_false_positive=is_noise,
            requires_deep_reasoning=requires_deep,
            overall_confidence=round(confidence, 3),
            urgency_score=urgency,
            questions=questions,
        )

    def _simulate_gemini4_diagnosis(
        self,
        event: TelemetryEvent,
        triage: DecisionTriage,
        sop: dict[str, Any],
        model_id: str,
        start: float,
    ) -> DiagnosisPlan:
        metrics_str = ", ".join(f"{k}={v}" for k, v in event.metrics.items()) or "no numeric metrics"
        photo_note = (
            f" Multimodal photo inspection confirms: '{event.photo_caption}'."
            if event.photo_caption or event.photo_base64
            else ""
        )

        if triage.is_noisy_false_positive:
            root_cause = (
                f"Transient telemetry chatter on {event.asset_id} ({metrics_str}). "
                "Single-packet RS485/OCPP jitter self-recovered within 300ms; no bay degradation detected."
            )
            trace = [
                f"Gemini Decisions API scored is_noisy_false_positive=0.96 (confidence {triage.overall_confidence:.2f}).",
                f"Cross-checked {sop['sop_id']} noise-suppression thresholds against rolling logs.",
                "Routed to telemetry hygiene suppression to prevent technician alert fatigue.",
            ]
            revenue_risk = 0
        elif triage.fault_category == "AMBIGUOUS_HARDWARE_FAULT":
            root_cause = (
                f"Correlated partial anomaly on {event.asset_id} ({metrics_str}) without a single conclusive "
                f"failure signature.{photo_note} Confidence ({triage.overall_confidence:.2f}) is below the "
                f"{self._settings.confidence_threshold:.2f} autonomous dispatch guardrail."
            )
            trace = [
                f"Gemini 4 Neon analyzed multi-metric correlation ({metrics_str}) alongside SOP catalog.",
                "Ruled out transient noise, but sensor drift overlaps strainer fouling vs. meter calibration error.",
                "Flagged for Human-in-the-Loop supervisor verification before issuing parts/bay lockout.",
            ]
            revenue_risk = 3800
        else:
            root_cause = (
                f"{sop['title']} detected on {event.asset_id} at {event.station_name} ({metrics_str})."
                f"{photo_note} Grounded in {sop['peso_reference']}."
            )
            trace = [
                f"Ingested telemetry ({metrics_str}) and matched {sop['sop_id']} ({sop['peso_reference']}).",
                f"Evaluated fault via {model_id} with severity={triage.severity.value} and confidence={triage.overall_confidence:.2f}.",
                "Generated deterministic remediation sequence and parts checklist for rapid bay recovery.",
            ]
            revenue_risk = (
                12500
                if triage.severity == SeverityLevel.CRITICAL
                else 6400 if triage.severity == SeverityLevel.HIGH else 2900
            )

        elapsed_ms = round(max(18.0, (time.perf_counter() - start) * 1000), 2)
        return DiagnosisPlan(
            model_used=model_id,
            mode="SIMULATED",
            latency_ms=elapsed_ms,
            root_cause_summary=root_cause,
            reasoning_trace=trace,
            matched_sop_id=sop["sop_id"],
            matched_sop_title=sop["title"],
            remediation_steps=list(sop["steps"]),
            estimated_fix_minutes=int(sop["estimated_fix_minutes"]),
            recommended_parts=list(sop["required_parts"]),
            revenue_at_risk_inr_per_hr=revenue_risk,
        )

    def _match_sop(self, category: str, asset_type: AssetType) -> dict[str, Any]:
        if category in self._sops_by_category:
            return self._sops_by_category[category]
        # Fallback SOP matched by asset domain
        domain_map = {
            AssetType.FUEL_DISPENSER: "VAPOR_LOCK_OR_FLOW_DROP",
            AssetType.ATG_TANK: "ATG_WATER_INGRESS",
            AssetType.EV_CHARGER: "CCS2_CONNECTOR_OVERHEAT",
        }
        return self._sops_by_category.get(domain_map[asset_type], self._sops[0])

    @staticmethod
    def _build_telemetry_context(event: TelemetryEvent) -> str:
        return (
            f"Station={event.station_id} ({event.station_name}, {event.city}) | "
            f"Asset={event.asset_id} ({event.asset_type.value}) | "
            f"Metrics={json.dumps(event.metrics)} | "
            f"Logs={json.dumps(event.raw_logs)} | "
            f"PhotoNote={event.photo_caption or 'none'} | "
            f"SOPHint={event.sop_hint or 'none'}"
        )
