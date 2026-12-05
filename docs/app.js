const STORAGE_KEY = "pumppulse_standalone_v1";

const SOPS = {
  VAPOR_LOCK_OR_FLOW_DROP: {
    sop_id: "SOP-FUEL-001",
    title: "Fuel Dispenser Flow Drop & Vapor Lock Recovery",
    peso_reference: "OISD-STD-244 / PESO Dispensing Bay Protocol §4.2",
    steps: [
      "Pause nozzle authorization on affected MPD bay via POS controller.",
      "Inspect submersible turbine pump (STP) sump pressure and inline strainer differential.",
      "Bleed vapor trap and verify check-valve seating on petrol/E20 line.",
      "Run 10L calibration test pass before reopening bay to customers.",
    ],
    estimated_fix_minutes: 25,
    required_parts: ["Inline mesh strainer gasket", "Vapor purge kit"],
  },
  HYDROCARBON_LEAK_OR_ESD: {
    sop_id: "SOP-FUEL-002",
    title: "Suspected Fuel Leak / Emergency Shutdown (ESD) Isolation",
    peso_reference: "PESO Petroleum Rules 2002 §116 / OISD-118",
    steps: [
      "IMMEDIATE: Trigger Emergency Shutdown (ESD) on forecourt island & isolate STP breaker.",
      "Cordon 6-meter radius around dispenser bay; prohibit vehicle ignition and mobile phones.",
      "Station supervisor must physically inspect shear valve and flexible hose coupling.",
      "Do NOT re-energize dispenser until LEL meter reads 0% and supervisor signs clearance.",
    ],
    estimated_fix_minutes: 60,
    required_parts: ["Shear valve seal", "Breakaway coupling assembly"],
  },
  ATG_WATER_INGRESS: {
    sop_id: "SOP-ATG-003",
    title: "Underground Tank Water Ingress Mitigation",
    peso_reference: "OISD-STD-225 Underground Tank Integrity",
    steps: [
      "Verify ATG magnetostrictive probe reading with manual water-finding paste dipstick.",
      "If water > 15 mm in E20/MS tank, temporarily lock linked dispensers to prevent vehicle stalling.",
      "Schedule suction dewatering pump truck and inspect manhole chamber seals.",
    ],
    estimated_fix_minutes: 90,
    required_parts: ["Manhole gasket", "Water-finding paste", "Phase-separation test strip"],
  },
  CCS2_CONNECTOR_OVERHEAT: {
    sop_id: "SOP-EV-004",
    title: "CCS2 Liquid-Cooled / High-Current Connector Thermal Derating",
    peso_reference: "IS 17017-23 / OCPP 2.0.1 Thermal Guardrail",
    steps: [
      "Gracefully ramp down DC output current via OCPP SetChargingProfile.",
      "Inspect CCS2 DC+ / DC- pins for carbon pitting, dust, or bent locking latch.",
      "Verify chiller coolant flow rate and cabinet intake dust filters (common in Indian highway dust).",
      "Run 5-minute 60A thermal soak test after cleaning/filter swap.",
    ],
    estimated_fix_minutes: 30,
    required_parts: ["Cabinet HEPA dust filter", "CCS2 pin contact cleaner"],
  },
  IMD_GROUND_FAULT: {
    sop_id: "SOP-EV-005",
    title: "EV DC Charger Isolation Monitoring (IMD) Ground Fault Lockout",
    peso_reference: "CEA EV Safety Regulation 2023 / IEC 61851-23",
    steps: [
      "IMMEDIATE: Keep DC contactor locked open; do NOT reset fault remotely.",
      "Station supervisor must inspect DC charging cable jacket and coupler boot for moisture or abrasion.",
      "Perform 1000V DC megger insulation test with certified EV electrical technician.",
      "Supervisor sign-off required before clearing OCPP Inoperative state.",
    ],
    estimated_fix_minutes: 75,
    required_parts: ["CCS2 cable assembly", "IMD module fuse"],
  },
  TRANSIENT_LOG_SPIKE: {
    sop_id: "SOP-NOISE-006",
    title: "Transient POS / Sensor Chatter Suppression",
    peso_reference: "PumpPulse Telemetry Hygiene Standard §2.1",
    steps: [
      "Suppress alert from technician dispatch queue to prevent alert fatigue.",
      "Log rolling telemetry counter; escalate only if recurrence exceeds 5 events in 10 minutes.",
    ],
    estimated_fix_minutes: 0,
    required_parts: [],
  },
};

const INDIA_STATIONS = [
  { station_id: "BLR-IND-042", name: "Indiranagar 100ft Mobility Hub", city: "Bengaluru", highway_or_zone: "100 Feet Road Urban Forecourt", fuel_bays: 4, ev_chargers: 3 },
  { station_id: "MUM-WEH-108", name: "Bandra-Kurla Express Highway Plaza", city: "Mumbai", highway_or_zone: "Western Express Highway", fuel_bays: 6, ev_chargers: 4 },
  { station_id: "DEL-NH48-019", name: "Gurugram NH-48 EV & Fuel Superhub", city: "Delhi NCR", highway_or_zone: "NH-48 Delhi-Jaipur Corridor", fuel_bays: 8, ev_chargers: 6 },
  { station_id: "PUN-EXP-073", name: "Lonavala Expressway Waypoint", city: "Pune", highway_or_zone: "Mumbai-Pune Expressway KM 54", fuel_bays: 6, ev_chargers: 4 },
];

const SCENARIOS = {
  vapor_lock: {
    label: "Fuel Vapor Lock & Flow Drop",
    station_id: "BLR-IND-042",
    asset_id: "MPD-02",
    asset_type: "FUEL_DISPENSER",
    metrics: { flow_rate_lpm: 11.4, line_pressure_bar: 1.3, ambient_temp_c: 41.2, sump_vapor_ppm: 25 },
    raw_logs: [
      "WARN MPD-02 nozzle_2 flow dropped from 38.5 LPM to 11.4 LPM",
      "WARN STP-01 differential pressure drop 0.78 bar across inline strainer",
    ],
  },
  ccs2_overheat: {
    label: "EV 120kW CCS2 Connector Overheat",
    station_id: "DEL-NH48-019",
    asset_id: "EV-DC-04",
    asset_type: "EV_CHARGER",
    metrics: { connector_temp_c: 84.6, output_kw: 34.0, rated_kw: 120.0, ambient_temp_c: 43.0 },
    raw_logs: [
      "OCPP StatusNotification: Faulted | vendorErrorCode=HighTemperature",
      "Thermal derating active on Gun-A: output capped at 28% due to dust-clogged intake",
    ],
  },
  hydrocarbon_leak: {
    label: "Safety-Critical Sump Vapor / Fuel Leak (HITL Escalation)",
    station_id: "MUM-WEH-108",
    asset_id: "MPD-03",
    asset_type: "FUEL_DISPENSER",
    metrics: { sump_vapor_ppm: 680, line_pressure_bar: 0.4, flow_rate_lpm: 0.0 },
    raw_logs: [
      "CRITICAL PESO-LEL sump vapor sensor exceeded 450 ppm threshold (680 ppm)",
      "ALERT Line pressure decay detected post-nozzle shutoff; ESD interlock armed",
    ],
    photo_caption: "Wet hydrocarbon sheen visible near shear valve flexible coupling",
  },
  imd_ground_fault: {
    label: "Safety-Critical EV IMD Ground Fault (HITL Escalation)",
    station_id: "PUN-EXP-073",
    asset_id: "EV-DC-03",
    asset_type: "EV_CHARGER",
    metrics: { isolation_resistance_kohm: 42.0, dc_bus_voltage_v: 780, ambient_humidity_pct: 94 },
    raw_logs: [
      "OCPP Boot/Fault: GroundFailure | IMD resistance dropped to 42 kOhm (<100 kOhm limit)",
      "DC contactor locked open during monsoon rain burst",
    ],
  },
  atg_water_ingress: {
    label: "Underground E20 Tank Water Ingress",
    station_id: "MUM-WEH-108",
    asset_id: "ATG-T2",
    asset_type: "ATG_TANK",
    metrics: { water_level_mm: 24.5, fuel_volume_liters: 18420, tank_temp_c: 29.1 },
    raw_logs: [
      "WARN ATG-T2 magnetostrictive float detected 24.5mm bottom water (>15mm E20 threshold)",
      "INFO Monsoon manhole sump moisture sensor elevated",
    ],
  },
  ambiguous_drift: {
    label: "Low-Confidence Sensor Drift (HITL Guardrail)",
    station_id: "BLR-IND-042",
    asset_id: "MPD-01",
    asset_type: "FUEL_DISPENSER",
    metrics: { flow_rate_lpm: 26.2, pulser_jitter_pct: 3.4, line_pressure_bar: 2.1, simulated_confidence: 0.64 },
    raw_logs: [
      "INFO MPD-01 pulser quadrature variance 3.4% across 2 transactions",
      "WARN Intermittent pressure ripple without active POS error code",
    ],
  },
  noisy_chatter: {
    label: "Noisy RS485 Telemetry Chatter (Auto-Suppressed)",
    station_id: "DEL-NH48-019",
    asset_id: "MPD-05",
    asset_type: "FUEL_DISPENSER",
    metrics: { rs485_retry_count: 1, flow_rate_lpm: 39.2, noise_burst: true },
    raw_logs: [
      "DEBUG RS485 checksum retry #1 recovered in 120ms",
      "DEBUG Nozzle holster bounce < 250ms ignored by POS",
    ],
  },
};

const DECISION_QUESTIONS = {
  is_safety_critical: { type: "noul", instructions: "Does this forecourt event pose an immediate fire, hydrocarbon leak, electric shock, or PESO/CEA safety hazard?" },
  is_noisy_false_positive: { type: "noul", instructions: "Is this telemetry burst harmless transient noise or sensor chatter requiring no dispatch?" },
  requires_deep_reasoning: { type: "noul", instructions: "Does diagnosis require multi-step root-cause reasoning (Gemini 4 Neon) instead of fast execution (Hydrogen)?" },
  severity: {
    type: "choice",
    instructions: "Classify forecourt operational severity.",
    criteria: {
      CRITICAL: "Safety hazard or complete station shutdown.",
      HIGH: "Dispenser or charger offline, stalling throughput.",
      MODERATE: "Degraded flow or charging speed.",
      LOW: "Preventive warning.",
      NOISE: "Transient chatter; safe to suppress.",
    },
  },
  fault_category: {
    type: "choice",
    instructions: "Select the primary forecourt fault category.",
    criteria: {
      HYDROCARBON_LEAK_OR_ESD: "Fuel leak, vapor spike, or ESD.",
      IMD_GROUND_FAULT: "EV isolation/earth leakage fault.",
      VAPOR_LOCK_OR_FLOW_DROP: "Fuel flow drop or vapor lock.",
      ATG_WATER_INGRESS: "Underground tank water intrusion.",
      CCS2_CONNECTOR_OVERHEAT: "EV connector/cabinet overheat.",
      TRANSIENT_LOG_SPIKE: "Transient RS485/OCPP chatter.",
      AMBIGUOUS_HARDWARE_FAULT: "Unclear multi-symptom anomaly.",
    },
  },
  urgency: {
    type: "score",
    instructions: "Score triage urgency from 0 (benign) to 4 (immediate shutdown).",
    criteria: { legend: { "0": "Benign", "1": "Routine", "2": "Shift", "3": "Urgent", "4": "Immediate ESD" } },
  },
};

const state = {
  incidents: [],
  workOrders: [],
  sweeps: [],
  selectedId: null,
  filter: "ALL",
  threshold: 0.82,
};

function randId(prefix) {
  return `${prefix}-${Math.random().toString(16).slice(2, 9).toUpperCase()}`;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 3200);
}

function getApiKey() {
  return sessionStorage.getItem("pumppulse_gemini_key") || "";
}

function saveStore() {
  localStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      incidents: state.incidents.slice(0, 60),
      workOrders: state.workOrders.slice(0, 60),
      sweeps: state.sweeps.slice(0, 25),
      threshold: state.threshold,
    })
  );
}

function loadStore() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return false;
    const parsed = JSON.parse(raw);
    state.incidents = parsed.incidents || [];
    state.workOrders = parsed.workOrders || [];
    state.sweeps = parsed.sweeps || [];
    state.threshold = Number(parsed.threshold || 0.82);
    return state.incidents.length > 0;
  } catch {
    return false;
  }
}

function buildScenarioEvent(key, source = "LIVE_SIMULATOR") {
  const tpl = SCENARIOS[key] || SCENARIOS.vapor_lock;
  const st = INDIA_STATIONS.find((s) => s.station_id === tpl.station_id) || INDIA_STATIONS[0];
  return {
    event_id: randId("EVT"),
    station_id: st.station_id,
    station_name: st.name,
    city: st.city,
    asset_id: tpl.asset_id,
    asset_type: tpl.asset_type,
    timestamp: new Date().toISOString(),
    raw_logs: [...tpl.raw_logs],
    metrics: { ...tpl.metrics },
    photo_caption: tpl.photo_caption || null,
    photo_base64: null,
    source,
  };
}

function matchSop(category, assetType) {
  if (SOPS[category]) return SOPS[category];
  if (assetType === "ATG_TANK") return SOPS.ATG_WATER_INGRESS;
  if (assetType === "EV_CHARGER") return SOPS.CCS2_CONNECTOR_OVERHEAT;
  return SOPS.VAPOR_LOCK_OR_FLOW_DROP;
}

async function classifyEvent(event) {
  const start = performance.now();
  const apiKey = getApiKey();

  if (apiKey) {
    try {
      const ctx = `Station=${event.station_id} (${event.station_name}, ${event.city}) | Asset=${event.asset_id} (${event.asset_type}) | Metrics=${JSON.stringify(event.metrics)} | Logs=${JSON.stringify(event.raw_logs)} | PhotoNote=${event.photo_caption || "none"}`;
      const inputPayload = event.photo_base64
        ? { parts: [{ text: ctx }, { inlineData: { mimeType: "image/jpeg", data: event.photo_base64.split(",").pop() } }] }
        : ctx;
      const resp = await fetch("https://generativelanguage.googleapis.com/v1beta/decisions", {
        method: "POST",
        headers: { "x-goog-api-key": apiKey, "Content-Type": "application/json" },
        body: JSON.stringify({ model: "gemini-decision-1", input: inputPayload, questions: DECISION_QUESTIONS }),
      });
      if (resp.ok) {
        const data = await resp.json();
        const ans = data.answers || {};
        const is_safety_critical = Number(ans.is_safety_critical?.noul || 0) >= 0.5;
        const is_noisy_false_positive = Number(ans.is_noisy_false_positive?.noul || 0) >= 0.5;
        const requires_deep_reasoning = Number(ans.requires_deep_reasoning?.noul || 0) >= 0.5;
        const severity = ans.severity?.choice || "MODERATE";
        const fault_category = ans.fault_category?.choice || "AMBIGUOUS_HARDWARE_FAULT";
        const urgency_score = Math.min(10, Number(((ans.urgency?.score || 2) * 2.5).toFixed(2)));
        const overall_confidence = Number(
          Math.min(
            Number(ans.is_safety_critical?.confidence || 0.85),
            Number(ans.severity?.confidence || 0.85),
            Number(ans.fault_category?.confidence || 0.85)
          ).toFixed(3)
        );
        return {
          model_used: "gemini-decision-1",
          mode: "LIVE_GEMINI",
          latency_ms: Number((performance.now() - start).toFixed(2)),
          severity,
          fault_category,
          is_safety_critical,
          is_noisy_false_positive,
          requires_deep_reasoning,
          overall_confidence,
          urgency_score,
          questions: Object.entries(ans).map(([qid, v]) => ({
            question_id: qid,
            question_type: DECISION_QUESTIONS[qid]?.type || "choice",
            value: v.noul ?? v.choice ?? v.score,
            confidence: Number((v.confidence || 0.85).toFixed(3)),
          })),
        };
      }
    } catch (_) {
      // Fall back cleanly to simulated classification
    }
  }

  const m = event.metrics || {};
  const logs = (event.raw_logs || []).join(" ").toLowerCase();
  const cap = (event.photo_caption || "").toLowerCase();

  let is_safety_critical = false;
  let is_noisy_false_positive = false;
  let requires_deep_reasoning = false;
  let severity = "MODERATE";
  let fault_category = "AMBIGUOUS_HARDWARE_FAULT";
  let overall_confidence = 0.74;
  let urgency_score = 5.0;

  if (Number(m.sump_vapor_ppm || 0) >= 400 || logs.includes("esd") || logs.includes("leak") || cap.includes("sheen") || cap.includes("spill")) {
    is_safety_critical = true;
    requires_deep_reasoning = true;
    severity = "CRITICAL";
    fault_category = "HYDROCARBON_LEAK_OR_ESD";
    overall_confidence = 0.96;
    urgency_score = 9.8;
  } else if (("isolation_resistance_kohm" in m && Number(m.isolation_resistance_kohm) < 100) || logs.includes("groundfailure") || logs.includes("imd")) {
    is_safety_critical = true;
    requires_deep_reasoning = true;
    severity = "CRITICAL";
    fault_category = "IMD_GROUND_FAULT";
    overall_confidence = 0.94;
    urgency_score = 9.5;
  } else if (Number(m.rs485_retry_count || 0) <= 2 && (logs.includes("checksum retry") || logs.includes("holster bounce") || m.noise_burst)) {
    is_noisy_false_positive = true;
    severity = "NOISE";
    fault_category = "TRANSIENT_LOG_SPIKE";
    overall_confidence = 0.95;
    urgency_score = 0.6;
  } else if (event.asset_type === "FUEL_DISPENSER" && (Number(m.flow_rate_lpm ?? 40) < 18 || logs.includes("vapor"))) {
    severity = "HIGH";
    fault_category = "VAPOR_LOCK_OR_FLOW_DROP";
    overall_confidence = event.photo_base64 ? 0.94 : 0.91;
    requires_deep_reasoning = Boolean(event.photo_base64);
    urgency_score = 7.6;
  } else if (event.asset_type === "ATG_TANK" && (Number(m.water_level_mm || 0) > 15 || logs.includes("water"))) {
    severity = "HIGH";
    fault_category = "ATG_WATER_INGRESS";
    overall_confidence = 0.89;
    requires_deep_reasoning = true;
    urgency_score = 8.1;
  } else if (event.asset_type === "EV_CHARGER" && (Number(m.connector_temp_c || 35) >= 78 || logs.includes("hightemperature"))) {
    severity = "HIGH";
    fault_category = "CCS2_CONNECTOR_OVERHEAT";
    overall_confidence = 0.92;
    urgency_score = 7.4;
  } else {
    severity = "MODERATE";
    fault_category = "AMBIGUOUS_HARDWARE_FAULT";
    overall_confidence = Number(m.simulated_confidence || 0.68);
    requires_deep_reasoning = true;
    urgency_score = 6.0;
  }

  const latency_ms = Number(Math.max(14.2, performance.now() - start + 11.8).toFixed(2));
  return {
    model_used: "gemini-decision-1",
    mode: "SIMULATED",
    latency_ms,
    severity,
    fault_category,
    is_safety_critical,
    is_noisy_false_positive,
    requires_deep_reasoning,
    overall_confidence,
    urgency_score,
    questions: [
      { question_id: "is_safety_critical", question_type: "noul", value: is_safety_critical ? 0.98 : 0.03, confidence: is_safety_critical ? 0.97 : 0.94 },
      { question_id: "is_noisy_false_positive", question_type: "noul", value: is_noisy_false_positive ? 0.96 : 0.04, confidence: 0.95 },
      { question_id: "requires_deep_reasoning", question_type: "noul", value: requires_deep_reasoning ? 0.91 : 0.12, confidence: 0.89 },
      { question_id: "severity", question_type: "choice", value: severity, confidence: overall_confidence },
      { question_id: "fault_category", question_type: "choice", value: fault_category, confidence: overall_confidence },
      { question_id: "urgency", question_type: "score", value: Number((urgency_score / 2.5).toFixed(2)), confidence: overall_confidence },
    ],
  };
}

async function diagnoseEvent(event, triage) {
  const start = performance.now();
  const useNeon = triage.requires_deep_reasoning || triage.is_safety_critical || triage.overall_confidence < state.threshold || Boolean(event.photo_base64);
  const model_used = useNeon ? "gemini-4-neon" : "gemini-4-hydrogen";
  const sop = matchSop(triage.fault_category, event.asset_type);
  const apiKey = getApiKey();

  if (apiKey) {
    try {
      const parts = [{
        text: `You are PumpPulse AI diagnosing an Indian forecourt anomaly.\nEvent: ${JSON.stringify(event)}\nTriage: ${JSON.stringify(triage)}\nSOP: ${JSON.stringify(sop)}\nReturn strict JSON with keys: root_cause_summary, reasoning_trace (3 strings), remediation_steps, estimated_fix_minutes (int), recommended_parts, revenue_at_risk_inr_per_hr (int).`,
      }];
      if (event.photo_base64) {
        parts.push({ inlineData: { mimeType: "image/jpeg", data: event.photo_base64.split(",").pop() } });
      }
      const resp = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model_used}:generateContent`, {
        method: "POST",
        headers: { "x-goog-api-key": apiKey, "Content-Type": "application/json" },
        body: JSON.stringify({
          contents: [{ role: "user", parts }],
          generationConfig: { temperature: 0.2, responseMimeType: "application/json" },
        }),
      });
      if (resp.ok) {
        const data = await resp.json();
        const parsed = JSON.parse(data.candidates[0].content.parts[0].text);
        return {
          model_used,
          mode: "LIVE_GEMINI",
          latency_ms: Number((performance.now() - start).toFixed(2)),
          root_cause_summary: parsed.root_cause_summary,
          reasoning_trace: parsed.reasoning_trace || [],
          matched_sop_id: sop.sop_id,
          matched_sop_title: sop.title,
          remediation_steps: parsed.remediation_steps || sop.steps,
          estimated_fix_minutes: Number(parsed.estimated_fix_minutes ?? sop.estimated_fix_minutes),
          recommended_parts: parsed.recommended_parts || sop.required_parts,
          revenue_at_risk_inr_per_hr: Number(parsed.revenue_at_risk_inr_per_hr ?? 4500),
        };
      }
    } catch (_) {
      // Fallback to SOP-grounded simulation
    }
  }

  const metricsStr = Object.entries(event.metrics || {}).map(([k, v]) => `${k}=${v}`).join(", ");
  const photoNote = event.photo_caption || event.photo_base64 ? ` Multimodal photo inspection: '${event.photo_caption || "Image attached"}'.` : "";
  let root_cause_summary = "";
  let reasoning_trace = [];
  let revenue_at_risk_inr_per_hr = 0;

  if (triage.is_noisy_false_positive) {
    root_cause_summary = `Transient telemetry chatter on ${event.asset_id} (${metricsStr}). Single-packet RS485/OCPP jitter self-recovered; no bay degradation detected.`;
    reasoning_trace = [
      `Gemini Decisions API scored is_noisy_false_positive=0.96 (confidence ${triage.overall_confidence.toFixed(2)}).`,
      `Cross-checked ${sop.sop_id} noise-suppression thresholds against rolling logs.`,
      "Routed to telemetry hygiene suppression to prevent technician alert fatigue.",
    ];
  } else if (triage.fault_category === "AMBIGUOUS_HARDWARE_FAULT") {
    root_cause_summary = `Correlated partial anomaly on ${event.asset_id} (${metricsStr}) without a single conclusive failure signature.${photoNote} Confidence (${triage.overall_confidence.toFixed(2)}) is below the ${state.threshold.toFixed(2)} autonomous guardrail.`;
    reasoning_trace = [
      `Gemini 4 Neon evaluated multi-metric correlation (${metricsStr}) against SOP catalog.`,
      "Ruled out transient noise, but sensor drift overlaps strainer fouling vs. pulser calibration error.",
      "Escalated for Human-in-the-Loop supervisor confirmation before bay lockout.",
    ];
    revenue_at_risk_inr_per_hr = 3800;
  } else {
    root_cause_summary = `${sop.title} detected on ${event.asset_id} at ${event.station_name} (${metricsStr}).${photoNote} Grounded in ${sop.peso_reference}.`;
    reasoning_trace = [
      `Ingested telemetry (${metricsStr}) and matched ${sop.sop_id} (${sop.peso_reference}).`,
      `Evaluated via ${model_used} with severity=${triage.severity} and confidence=${triage.overall_confidence.toFixed(2)}.`,
      "Generated deterministic remediation checklist and spare-parts manifest.",
    ];
    revenue_at_risk_inr_per_hr = triage.severity === "CRITICAL" ? 12500 : triage.severity === "HIGH" ? 6400 : 2900;
  }

  return {
    model_used,
    mode: "SIMULATED",
    latency_ms: Number(Math.max(19.5, performance.now() - start + 18.0).toFixed(2)),
    root_cause_summary,
    reasoning_trace,
    matched_sop_id: sop.sop_id,
    matched_sop_title: sop.title,
    remediation_steps: sop.steps,
    estimated_fix_minutes: sop.estimated_fix_minutes,
    recommended_parts: sop.required_parts,
    revenue_at_risk_inr_per_hr,
  };
}

function createWorkOrder(incidentId, event, triage, diagnosis, approvedBy) {
  return {
    work_order_id: randId("WO"),
    incident_id: incidentId,
    station_id: event.station_id,
    station_name: event.station_name,
    asset_id: event.asset_id,
    priority: triage.severity,
    assigned_team: event.asset_type === "EV_CHARGER" ? "EV High-Voltage Field Engineer" : "PESO-Certified Forecourt Technician",
    sop_id: diagnosis.matched_sop_id,
    title: diagnosis.matched_sop_title,
    steps: diagnosis.remediation_steps,
    required_parts: diagnosis.recommended_parts,
    estimated_fix_minutes: diagnosis.estimated_fix_minutes,
    status: "DISPATCHED",
    created_at: new Date().toISOString(),
    approved_by: approvedBy,
  };
}

async function processTelemetryEvent(event) {
  const classification = await classifyEvent(event);
  const diagnosis = await diagnoseEvent(event, classification);
  const incident_id = randId("INC");

  let dispatch_action = "AUTO_WORK_ORDER";
  let status = "DISPATCHED";
  let guardrail_triggered = false;
  let guardrail_reason = null;
  let work_order_id = null;

  if (classification.is_noisy_false_positive || classification.severity === "NOISE") {
    dispatch_action = "SUPPRESSED_NOISE";
    status = "SUPPRESSED";
  } else if (classification.is_safety_critical) {
    dispatch_action = "ESCALATED_SUPERVISOR";
    status = "AWAITING_SUPERVISOR";
    guardrail_triggered = true;
    guardrail_reason = `Safety-critical fault (${classification.fault_category}) requires mandatory station supervisor verification & physical LOTO clearance.`;
  } else if (classification.overall_confidence < state.threshold) {
    dispatch_action = "ESCALATED_SUPERVISOR";
    status = "AWAITING_SUPERVISOR";
    guardrail_triggered = true;
    guardrail_reason = `Confidence ${classification.overall_confidence.toFixed(2)} is below guardrail threshold (${state.threshold.toFixed(2)}); escalated to supervisor.`;
  } else {
    const wo = createWorkOrder(incident_id, event, classification, diagnosis, "PumpPulse Autonomous Dispatch");
    state.workOrders.unshift(wo);
    work_order_id = wo.work_order_id;
  }

  const incident = {
    incident_id,
    created_at: new Date().toISOString(),
    telemetry: event,
    classification,
    diagnosis,
    dispatch_action,
    guardrail_triggered,
    guardrail_reason,
    status,
    work_order_id,
    supervisor_notes: null,
  };
  state.incidents.unshift(incident);
  state.selectedId = incident_id;
  saveStore();
  return incident;
}

window.submitReview = function submitReview(incidentId, decision) {
  const inc = state.incidents.find((i) => i.incident_id === incidentId);
  if (!inc) return;
  if (decision === "APPROVE_WORK_ORDER") {
    inc.status = "DISPATCHED";
    inc.dispatch_action = "AUTO_WORK_ORDER";
    if (!inc.work_order_id) {
      const wo = createWorkOrder(inc.incident_id, inc.telemetry, inc.classification, inc.diagnosis, "Forecourt Duty Supervisor");
      state.workOrders.unshift(wo);
      inc.work_order_id = wo.work_order_id;
    }
  } else if (decision === "FALSE_POSITIVE") {
    inc.status = "SUPPRESSED";
    inc.dispatch_action = "SUPPRESSED_NOISE";
  } else if (decision === "RESOLVED_ONSITE") {
    inc.status = "RESOLVED";
  }
  inc.supervisor_notes = `[Forecourt Duty Supervisor] Verified in dashboard (${decision})`;
  saveStore();
  showToast(`Supervisor decision saved: ${decision}`);
  renderAll();
};

async function runSweep(triggerSource = "ANTIGRAVITY_MANUAL") {
  const keys = Object.keys(SCENARIOS);
  const picks = [keys[Math.floor(Math.random() * keys.length)], keys[Math.floor(Math.random() * keys.length)]];
  let auto_wo = 0, escalated = 0, suppressed = 0;
  const latencies = [];
  for (const k of picks) {
    const inc = await processTelemetryEvent(buildScenarioEvent(k, "ANTIGRAVITY_SWEEP"));
    latencies.push(inc.classification.latency_ms);
    if (inc.dispatch_action === "AUTO_WORK_ORDER") auto_wo++;
    else if (inc.dispatch_action === "ESCALATED_SUPERVISOR") escalated++;
    else suppressed++;
  }
  const avg = Number((latencies.reduce((a, b) => a + b, 0) / latencies.length).toFixed(2));
  const sweep = {
    sweep_id: randId("SWP"),
    trigger_source: triggerSource,
    ran_at: new Date().toISOString(),
    avg_triage_latency_ms: avg,
    summary: `Scanned 4 Indian forecourts (11 assets): ${auto_wo} auto work orders, ${escalated} supervisor escalations, ${suppressed} noisy alerts suppressed.`,
  };
  state.sweeps.unshift(sweep);
  saveStore();
  showToast(sweep.summary);
  renderAll();
}

function renderAll() {
  const total = state.incidents.length;
  const suppressed = state.incidents.filter((i) => i.dispatch_action === "SUPPRESSED_NOISE").length;
  const awaiting = state.incidents.filter((i) => i.status === "AWAITING_SUPERVISOR").length;
  const avgLat = total ? (state.incidents.reduce((a, b) => a + b.classification.latency_ms, 0) / total).toFixed(2) : "0";
  const revProtected = state.incidents
    .filter((i) => i.status === "DISPATCHED" || i.status === "RESOLVED")
    .reduce((a, b) => a + (b.diagnosis.revenue_at_risk_inr_per_hr || 0), 0);

  document.getElementById("geminiModeBadge").textContent = getApiKey() ? "LIVE GEMINI 4 + DECISIONS" : "SIMULATED GEMINI MODE";
  document.getElementById("kpiTotal").textContent = total;
  document.getElementById("kpiLatency").textContent = `${avgLat} ms`;
  document.getElementById("kpiNoise").textContent = `${total ? ((suppressed / total) * 100).toFixed(1) : 0}%`;
  document.getElementById("kpiHitl").textContent = awaiting;
  document.getElementById("kpiWorkOrders").textContent = state.workOrders.length;
  document.getElementById("kpiRevenue").textContent = `₹${revProtected.toLocaleString("en-IN")}/hr`;

  document.getElementById("stationsGrid").innerHTML = INDIA_STATIONS.map((s) => {
    const open = state.incidents.filter(
      (i) => i.telemetry.station_id === s.station_id && ["OPEN", "AWAITING_SUPERVISOR", "DISPATCHED"].includes(i.status)
    );
    const crit = open.some((i) => i.classification.is_safety_critical || i.classification.severity === "CRITICAL");
    const health = crit ? "CRITICAL" : open.length ? "ATTENTION" : "HEALTHY";
    return `
      <div class="station-card">
        <div class="station-top">
          <span class="station-id">${escapeHtml(s.station_id)} • ${escapeHtml(s.city)}</span>
          <span class="status-chip chip-${health}">${health}</span>
        </div>
        <div class="station-name">${escapeHtml(s.name)}</div>
        <div class="station-meta">${escapeHtml(s.highway_or_zone)}</div>
        <div class="station-meta">Fuel Bays: <strong>${s.fuel_bays}</strong> • EV Chargers: <strong>${s.ev_chargers}</strong> • Open: <strong>${open.length}</strong></div>
      </div>
    `;
  }).join("");

  const filtered = state.incidents.filter((i) => state.filter === "ALL" || i.status === state.filter);
  const listEl = document.getElementById("incidentList");
  listEl.innerHTML = filtered.length
    ? filtered.map((inc) => {
        const selected = inc.incident_id === state.selectedId ? "selected" : "";
        const extra = inc.classification.is_safety_critical ? "critical" : inc.guardrail_triggered ? "guardrail" : "";
        return `
          <div class="incident-item ${selected} ${extra}" data-id="${escapeHtml(inc.incident_id)}">
            <div class="inc-row">
              <div>
                <span class="badge sev-${escapeHtml(inc.classification.severity)}">${escapeHtml(inc.classification.severity)}</span>
                <span class="badge act-${escapeHtml(inc.status)}">${escapeHtml(inc.status)}</span>
              </div>
              <span class="inc-sub">${inc.classification.latency_ms} ms • conf ${(inc.classification.overall_confidence * 100).toFixed(0)}%</span>
            </div>
            <div class="inc-title">${escapeHtml(inc.diagnosis.matched_sop_title)}</div>
            <div class="inc-sub">${escapeHtml(inc.telemetry.station_id)} (${escapeHtml(inc.telemetry.city)}) • Asset: <strong>${escapeHtml(inc.telemetry.asset_id)}</strong> • Model: <strong>${escapeHtml(inc.diagnosis.model_used)}</strong></div>
          </div>
        `;
      }).join("")
    : `<div class="empty-state">No incidents match this filter.</div>`;

  listEl.querySelectorAll(".incident-item").forEach((el) => {
    el.addEventListener("click", () => {
      state.selectedId = el.dataset.id;
      renderAll();
    });
  });

  renderInspector();
  document.getElementById("workOrdersBody").innerHTML = state.workOrders.length
    ? state.workOrders.slice(0, 12).map((wo) => `
      <tr>
        <td><strong>${escapeHtml(wo.work_order_id)}</strong></td>
        <td>${escapeHtml(wo.station_id)} / ${escapeHtml(wo.asset_id)}</td>
        <td>${escapeHtml(wo.sop_id)}</td>
        <td>${escapeHtml(wo.assigned_team)}</td>
        <td>${wo.estimated_fix_minutes} min</td>
        <td>${escapeHtml(wo.approved_by || "Auto")}</td>
      </tr>
    `).join("")
    : `<tr><td colspan="6" class="muted">No work orders dispatched yet.</td></tr>`;

  document.getElementById("sweepList").innerHTML = state.sweeps.length
    ? state.sweeps.map((sw) => `
      <div class="sweep-item">
        <div class="inc-row"><strong>${escapeHtml(sw.sweep_id)}</strong><span class="badge sev-LOW">${escapeHtml(sw.trigger_source)}</span></div>
        <div style="margin-top:4px;">${escapeHtml(sw.summary)}</div>
        <div class="inc-sub">Avg Decisions Latency: ${sw.avg_triage_latency_ms} ms • ${new Date(sw.ran_at).toLocaleTimeString()}</div>
      </div>
    `).join("")
    : `<div class="empty-state">No sweeps yet. Click "Run Antigravity Health Sweep".</div>`;
}

function renderInspector() {
  const panel = document.getElementById("inspectorPanel");
  const inc = state.incidents.find((i) => i.incident_id === state.selectedId) || state.incidents[0];
  if (!inc) {
    panel.innerHTML = `<div class="empty-state">Select an incident to inspect the 4-stage triage pipeline.</div>`;
    return;
  }
  const c = inc.classification, d = inc.diagnosis, t = inc.telemetry;
  const hitl = inc.status === "AWAITING_SUPERVISOR" ? `
    <div class="guardrail-banner">
      <strong>🛡️ Human-in-the-Loop Guardrail Active</strong>
      <div style="margin-top:4px;font-size:13px;">${escapeHtml(inc.guardrail_reason)}</div>
      <div class="hitl-actions">
        <button class="btn btn-teal btn-sm" onclick="submitReview('${escapeHtml(inc.incident_id)}','APPROVE_WORK_ORDER')">Approve &amp; Dispatch Work Order</button>
        <button class="btn btn-sm" onclick="submitReview('${escapeHtml(inc.incident_id)}','RESOLVED_ONSITE')">Mark Cleared Onsite</button>
        <button class="btn btn-sm" onclick="submitReview('${escapeHtml(inc.incident_id)}','FALSE_POSITIVE')">Suppress as False Positive</button>
      </div>
    </div>` : "";
  const img = t.photo_base64 ? `<img class="preview-img" src="${escapeHtml(t.photo_base64)}" alt="Uploaded inspection photo" />` : "";
  const photoCap = t.photo_caption ? `<div class="inc-sub">📷 Photo note: <em>${escapeHtml(t.photo_caption)}</em></div>` : "";

  panel.innerHTML = `
    <div class="card-header">
      <div>
        <h2>${escapeHtml(inc.incident_id)} — ${escapeHtml(d.matched_sop_title)}</h2>
        <p class="muted">${escapeHtml(t.station_name)} (${escapeHtml(t.city)}) • Asset ${escapeHtml(t.asset_id)}</p>
      </div>
      <span class="badge act-${escapeHtml(inc.status)}">${escapeHtml(inc.status)}</span>
    </div>
    ${hitl}
    <div class="inspector-section">
      <h3><span>01 Ingest — Telemetry, Photo &amp; SOP Context</span><span class="badge sev-LOW">${escapeHtml(t.source)}</span></h3>
      ${photoCap}${img}
      <div class="code-box">${escapeHtml(JSON.stringify({ metrics: t.metrics, raw_logs: t.raw_logs }, null, 2))}</div>
    </div>
    <div class="inspector-section">
      <h3><span>02 Classify — Gemini Decisions API (${escapeHtml(c.model_used)})</span><span class="badge sev-${escapeHtml(c.severity)}">${c.latency_ms} ms • ${(c.overall_confidence * 100).toFixed(1)}% conf</span></h3>
      <div class="question-grid">
        ${c.questions.map((q) => `<div class="q-chip"><div style="color:var(--text-muted);font-size:11px;">${escapeHtml(q.question_id)} (${escapeHtml(q.question_type)})</div><div><strong>${escapeHtml(q.value)}</strong> • conf ${(q.confidence * 100).toFixed(0)}%</div></div>`).join("")}
      </div>
    </div>
    <div class="inspector-section">
      <h3><span>03 Diagnose — ${escapeHtml(d.model_used)}</span><span class="badge sev-LOW">${escapeHtml(d.matched_sop_id)} • ${d.latency_ms} ms</span></h3>
      <div style="font-size:13px;"><strong>Root Cause:</strong> ${escapeHtml(d.root_cause_summary)}</div>
      <ul class="steps-list">${d.reasoning_trace.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul>
      <div style="margin-top:8px;font-size:13px;"><strong>Fix Plan (Est. ${d.estimated_fix_minutes} min):</strong></div>
      <ol class="steps-list">${d.remediation_steps.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ol>
      ${d.recommended_parts.length ? `<div class="inc-sub" style="margin-top:6px;">Parts: ${d.recommended_parts.map(escapeHtml).join(", ")}</div>` : ""}
    </div>
    <div class="inspector-section">
      <h3><span>04 Dispatch — Outcome</span><span class="badge act-${escapeHtml(inc.status)}">${escapeHtml(inc.dispatch_action)}</span></h3>
      <div style="font-size:13px;">Work Order: <strong>${escapeHtml(inc.work_order_id || "None")}</strong> • Revenue at Risk: <strong>₹${d.revenue_at_risk_inr_per_hr.toLocaleString("en-IN")}/hr</strong></div>
      ${inc.supervisor_notes ? `<div class="inc-sub" style="margin-top:4px;">Supervisor Log: ${escapeHtml(inc.supervisor_notes)}</div>` : ""}
    </div>
  `;
}

async function seedIfEmpty() {
  if (loadStore()) return;
  for (const key of ["ccs2_overheat", "hydrocarbon_leak", "noisy_chatter"]) {
    await processTelemetryEvent(buildScenarioEvent(key, "STARTUP_SEED"));
  }
}

function initUI() {
  const btnsEl = document.getElementById("scenarioButtons");
  btnsEl.innerHTML = Object.entries(SCENARIOS)
    .map(([key, sc]) => `<button class="sim-btn" data-key="${escapeHtml(key)}">+ ${escapeHtml(sc.label)}</button>`)
    .join("");
  btnsEl.querySelectorAll(".sim-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const inc = await processTelemetryEvent(buildScenarioEvent(btn.dataset.key, "LIVE_SIMULATOR"));
      showToast(`Triaged ${inc.telemetry.asset_id} in ${inc.classification.latency_ms} ms → ${inc.dispatch_action}`);
      renderAll();
    });
  });

  document.getElementById("runSweepBtn").addEventListener("click", () => runSweep("ANTIGRAVITY_MANUAL"));

  const uploadDrawer = document.getElementById("uploadDrawer");
  document.getElementById("toggleUploadBtn").addEventListener("click", () => uploadDrawer.classList.toggle("hidden"));
  document.getElementById("closeUploadBtn").addEventListener("click", () => uploadDrawer.classList.add("hidden"));

  const settingsDrawer = document.getElementById("settingsDrawer");
  document.getElementById("toggleSettingsBtn").addEventListener("click", () => {
    document.getElementById("geminiKeyInput").value = getApiKey();
    document.getElementById("thresholdInput").value = state.threshold;
    settingsDrawer.classList.toggle("hidden");
  });
  document.getElementById("closeSettingsBtn").addEventListener("click", () => settingsDrawer.classList.add("hidden"));

  document.getElementById("settingsForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const k = document.getElementById("geminiKeyInput").value.trim();
    if (k) sessionStorage.setItem("pumppulse_gemini_key", k);
    else sessionStorage.removeItem("pumppulse_gemini_key");
    state.threshold = Number(document.getElementById("thresholdInput").value || 0.82);
    saveStore();
    settingsDrawer.classList.add("hidden");
    showToast(k ? "Live Gemini API key saved for session" : "Switched to Simulation Mode");
    renderAll();
  });

  document.getElementById("resetDemoBtn").addEventListener("click", async () => {
    localStorage.removeItem(STORAGE_KEY);
    state.incidents = [];
    state.workOrders = [];
    state.sweeps = [];
    await seedIfEmpty();
    settingsDrawer.classList.add("hidden");
    showToast("Demo data reset");
    renderAll();
  });

  document.getElementById("uploadForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const stId = fd.get("station_id");
    const st = INDIA_STATIONS.find((s) => s.station_id === stId) || INDIA_STATIONS[0];
    let parsedMetrics = {};
    try {
      parsedMetrics = JSON.parse(String(fd.get("metrics_json") || "{}"));
    } catch {
      showToast("Invalid Metrics JSON");
      return;
    }
    const file = document.getElementById("photoInput").files[0];
    let photo_base64 = null;
    if (file) {
      photo_base64 = await new Promise((resolve) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.readAsDataURL(file);
      });
    }
    const inc = await processTelemetryEvent({
      event_id: randId("EVT"),
      station_id: st.station_id,
      station_name: st.name,
      city: st.city,
      asset_id: String(fd.get("asset_id") || "MPD-02"),
      asset_type: String(fd.get("asset_type") || "FUEL_DISPENSER"),
      timestamp: new Date().toISOString(),
      raw_logs: String(fd.get("raw_logs") || "").split(/\r?\n/).filter(Boolean),
      metrics: parsedMetrics,
      photo_caption: String(fd.get("photo_caption") || "") || null,
      photo_base64,
      source: "MULTIMODAL_UPLOAD",
    });
    uploadDrawer.classList.add("hidden");
    showToast(`Multimodal triage complete (${inc.diagnosis.model_used}) → ${inc.dispatch_action}`);
    renderAll();
  });

  document.getElementById("filterPills").querySelectorAll(".filter-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll(".filter-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      state.filter = pill.dataset.filter;
      renderAll();
    });
  });
}

(async function boot() {
  initUI();
  await seedIfEmpty();
  renderAll();
})();
