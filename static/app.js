const state = {
  incidents: [],
  workOrders: [],
  overview: null,
  selectedId: null,
  filter: "ALL",
};

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 3200);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function fetchJson(url, opts) {
  const res = await fetch(url, opts);
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `HTTP ${res.status}`);
  }
  return res.json();
}

async function refreshAll() {
  const [overview, incidents, workOrders] = await Promise.all([
    fetchJson("/api/overview"),
    fetchJson("/api/incidents?limit=60"),
    fetchJson("/api/work-orders?limit=40"),
  ]);
  state.overview = overview;
  state.incidents = incidents;
  state.workOrders = workOrders;
  if (!state.selectedId && incidents.length > 0) {
    state.selectedId = incidents[0].incident_id;
  }
  renderOverview();
  renderIncidents();
  renderInspector();
  renderWorkOrders();
}

function renderOverview() {
  const ov = state.overview;
  if (!ov) return;
  const rt = ov.runtime;
  const m = ov.metrics;

  document.getElementById("geminiModeBadge").textContent =
    rt.gemini_mode === "LIVE_GEMINI" ? "LIVE GEMINI 4 + DECISIONS" : "SIMULATED GEMINI MODE";
  document.getElementById("storageBadge").textContent = rt.storage_backend;

  document.getElementById("kpiTotal").textContent = m.total_events_triaged;
  document.getElementById("kpiLatency").textContent = `${m.avg_decisions_latency_ms} ms`;
  document.getElementById("kpiNoise").textContent = `${m.noise_reduction_pct}%`;
  document.getElementById("kpiHitl").textContent = m.awaiting_supervisor;
  document.getElementById("kpiWorkOrders").textContent = m.active_work_orders;
  document.getElementById("kpiRevenue").textContent = `₹${m.revenue_protected_inr_hr.toLocaleString("en-IN")}/hr`;

  const stationsEl = document.getElementById("stationsGrid");
  stationsEl.innerHTML = ov.stations
    .map(
      (s) => `
      <div class="station-card">
        <div class="station-top">
          <span class="station-id">${escapeHtml(s.station_id)} • ${escapeHtml(s.city)}</span>
          <span class="status-chip chip-${escapeHtml(s.health_status)}">${escapeHtml(s.health_status)}</span>
        </div>
        <div class="station-name">${escapeHtml(s.name)}</div>
        <div class="station-meta">${escapeHtml(s.highway_or_zone)}</div>
        <div class="station-meta">Fuel Bays: <strong>${s.fuel_bays}</strong> • EV Chargers: <strong>${s.ev_chargers}</strong> • Open: <strong>${s.open_incidents}</strong></div>
      </div>
    `
    )
    .join("");

  const sweepsEl = document.getElementById("sweepList");
  if (!ov.recent_sweeps.length) {
    sweepsEl.innerHTML = `<div class="empty-state">No health-check sweeps recorded yet. Click "Run Antigravity Health Sweep".</div>`;
  } else {
    sweepsEl.innerHTML = ov.recent_sweeps
      .map(
        (sw) => `
        <div class="sweep-item">
          <div class="inc-row">
            <strong>${escapeHtml(sw.sweep_id)}</strong>
            <span class="badge sev-LOW">${escapeHtml(sw.trigger_source)}</span>
          </div>
          <div style="margin-top:4px;">${escapeHtml(sw.summary)}</div>
          <div class="inc-sub">Avg Decisions Latency: ${sw.avg_triage_latency_ms} ms • ${new Date(sw.ran_at).toLocaleTimeString()}</div>
        </div>
      `
      )
      .join("");
  }
}

function renderIncidents() {
  const listEl = document.getElementById("incidentList");
  const filtered = state.incidents.filter((inc) => {
    if (state.filter === "ALL") return true;
    return inc.status === state.filter;
  });

  if (!filtered.length) {
    listEl.innerHTML = `<div class="empty-state">No incidents match this filter.</div>`;
    return;
  }

  listEl.innerHTML = filtered
    .map((inc) => {
      const selected = inc.incident_id === state.selectedId ? "selected" : "";
      const extraClass = inc.classification.is_safety_critical
        ? "critical"
        : inc.guardrail_triggered
        ? "guardrail"
        : "";
      return `
        <div class="incident-item ${selected} ${extraClass}" data-id="${escapeHtml(inc.incident_id)}">
          <div class="inc-row">
            <div>
              <span class="badge sev-${escapeHtml(inc.classification.severity)}">${escapeHtml(inc.classification.severity)}</span>
              <span class="badge act-${escapeHtml(inc.status)}">${escapeHtml(inc.status)}</span>
            </div>
            <span class="inc-sub">${inc.classification.latency_ms} ms • conf ${(inc.classification.overall_confidence * 100).toFixed(0)}%</span>
          </div>
          <div class="inc-title">${escapeHtml(inc.diagnosis.matched_sop_title)}</div>
          <div class="inc-sub">
            ${escapeHtml(inc.telemetry.station_id)} (${escapeHtml(inc.telemetry.city)}) •
            Asset: <strong>${escapeHtml(inc.telemetry.asset_id)}</strong> •
            Model: <strong>${escapeHtml(inc.diagnosis.model_used)}</strong>
          </div>
        </div>
      `;
    })
    .join("");

  listEl.querySelectorAll(".incident-item").forEach((el) => {
    el.addEventListener("click", () => {
      state.selectedId = el.dataset.id;
      renderIncidents();
      renderInspector();
    });
  });
}

function renderInspector() {
  const panel = document.getElementById("inspectorPanel");
  const inc = state.incidents.find((i) => i.incident_id === state.selectedId);
  if (!inc) {
    panel.innerHTML = `<div class="empty-state">Select an incident to inspect the 4-stage triage pipeline.</div>`;
    return;
  }

  const c = inc.classification;
  const d = inc.diagnosis;
  const t = inc.telemetry;

  const hitlHtml =
    inc.status === "AWAITING_SUPERVISOR"
      ? `
      <div class="guardrail-banner">
        <strong>🛡️ Human-in-the-Loop Guardrail Active</strong>
        <div style="margin-top:4px;font-size:13px;">${escapeHtml(inc.guardrail_reason)}</div>
        <div class="hitl-actions">
          <button class="btn btn-teal btn-sm" onclick="submitReview('${escapeHtml(inc.incident_id)}','APPROVE_WORK_ORDER')">Approve &amp; Dispatch Work Order</button>
          <button class="btn btn-sm" onclick="submitReview('${escapeHtml(inc.incident_id)}','RESOLVED_ONSITE')">Mark Cleared Onsite</button>
          <button class="btn btn-sm" onclick="submitReview('${escapeHtml(inc.incident_id)}','FALSE_POSITIVE')">Suppress as False Positive</button>
        </div>
      </div>
    `
      : "";

  const photoHtml = t.photo_caption
    ? `<div class="inc-sub">📷 Photo note: <em>${escapeHtml(t.photo_caption)}</em></div>`
    : "";

  panel.innerHTML = `
    <div class="card-header">
      <div>
        <h2>${escapeHtml(inc.incident_id)} — ${escapeHtml(d.matched_sop_title)}</h2>
        <p class="muted">${escapeHtml(t.station_name)} (${escapeHtml(t.city)}) • Asset ${escapeHtml(t.asset_id)}</p>
      </div>
      <span class="badge act-${escapeHtml(inc.status)}">${escapeHtml(inc.status)}</span>
    </div>

    ${hitlHtml}

    <div class="inspector-section">
      <h3><span>01 Ingest — Telemetry, Photo &amp; SOP Context</span><span class="badge sev-LOW">${escapeHtml(t.source)}</span></h3>
      ${photoHtml}
      <div class="code-box">${escapeHtml(JSON.stringify({ metrics: t.metrics, raw_logs: t.raw_logs }, null, 2))}</div>
    </div>

    <div class="inspector-section">
      <h3><span>02 Classify — Gemini Decisions API (${escapeHtml(c.model_used)})</span><span class="badge sev-${escapeHtml(c.severity)}">${c.latency_ms} ms • ${(c.overall_confidence * 100).toFixed(1)}% conf</span></h3>
      <div class="question-grid">
        ${c.questions
          .map(
            (q) => `
          <div class="q-chip">
            <div style="color:var(--text-muted);font-size:11px;">${escapeHtml(q.question_id)} (${escapeHtml(q.question_type)})</div>
            <div><strong>${escapeHtml(q.value)}</strong> • conf ${(q.confidence * 100).toFixed(0)}%</div>
          </div>
        `
          )
          .join("")}
      </div>
    </div>

    <div class="inspector-section">
      <h3><span>03 Diagnose — ${escapeHtml(d.model_used)}</span><span class="badge sev-LOW">${escapeHtml(d.matched_sop_id)} • ${d.latency_ms} ms</span></h3>
      <div style="font-size:13px;"><strong>Root Cause:</strong> ${escapeHtml(d.root_cause_summary)}</div>
      <ul class="steps-list">
        ${d.reasoning_trace.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}
      </ul>
      <div style="margin-top:8px;font-size:13px;"><strong>Fix Plan (Est. ${d.estimated_fix_minutes} min):</strong></div>
      <ol class="steps-list">
        ${d.remediation_steps.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}
      </ol>
      ${
        d.recommended_parts.length
          ? `<div class="inc-sub" style="margin-top:6px;">Parts: ${d.recommended_parts.map(escapeHtml).join(", ")}</div>`
          : ""
      }
    </div>

    <div class="inspector-section">
      <h3><span>04 Dispatch — Outcome</span><span class="badge act-${escapeHtml(inc.status)}">${escapeHtml(inc.dispatch_action)}</span></h3>
      <div style="font-size:13px;">
        Work Order: <strong>${escapeHtml(inc.work_order_id || "None")}</strong> •
        Revenue at Risk: <strong>₹${d.revenue_at_risk_inr_per_hr.toLocaleString("en-IN")}/hr</strong>
      </div>
      ${
        inc.supervisor_notes
          ? `<div class="inc-sub" style="margin-top:4px;">Supervisor Log: ${escapeHtml(inc.supervisor_notes)}</div>`
          : ""
      }
    </div>
  `;
}

function renderWorkOrders() {
  const tbody = document.getElementById("workOrdersBody");
  if (!state.workOrders.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="muted">No work orders dispatched yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = state.workOrders
    .slice(0, 12)
    .map(
      (wo) => `
      <tr>
        <td><strong>${escapeHtml(wo.work_order_id)}</strong></td>
        <td>${escapeHtml(wo.station_id)} / ${escapeHtml(wo.asset_id)}</td>
        <td>${escapeHtml(wo.sop_id)}</td>
        <td>${escapeHtml(wo.assigned_team)}</td>
        <td>${wo.estimated_fix_minutes} min</td>
        <td>${escapeHtml(wo.approved_by || "Auto")}</td>
      </tr>
    `
    )
    .join("");
}

window.submitReview = async function submitReview(incidentId, decision) {
  try {
    await fetchJson(`/api/incidents/${incidentId}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        supervisor_name: "Forecourt Duty Supervisor",
        decision,
        notes: `Verified in dashboard (${decision})`,
      }),
    });
    showToast(`Supervisor decision saved: ${decision}`);
    await refreshAll();
  } catch (err) {
    showToast(`Error: ${err.message}`);
  }
};

async function initScenarios() {
  const scenarios = await fetchJson("/api/scenarios");
  const container = document.getElementById("scenarioButtons");
  container.innerHTML = scenarios
    .map(
      (sc) => `<button class="sim-btn" data-key="${escapeHtml(sc.key)}">+ ${escapeHtml(sc.label)}</button>`
    )
    .join("");

  container.querySelectorAll(".sim-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        const inc = await fetchJson(`/api/simulate/${btn.dataset.key}`, { method: "POST" });
        state.selectedId = inc.incident_id;
        showToast(`Triaged ${inc.telemetry.asset_id} in ${inc.classification.latency_ms} ms → ${inc.dispatch_action}`);
        await refreshAll();
      } catch (err) {
        showToast(`Simulation failed: ${err.message}`);
      } finally {
        btn.disabled = false;
      }
    });
  });
}

function initListeners() {
  document.getElementById("runSweepBtn").addEventListener("click", async () => {
    try {
      const sweep = await fetchJson("/api/health-check/run?trigger_source=ANTIGRAVITY_MANUAL&event_count=2", {
        method: "POST",
      });
      showToast(sweep.summary);
      await refreshAll();
    } catch (err) {
      showToast(`Sweep failed: ${err.message}`);
    }
  });

  const drawer = document.getElementById("uploadDrawer");
  document.getElementById("toggleUploadBtn").addEventListener("click", () => drawer.classList.toggle("hidden"));
  document.getElementById("closeUploadBtn").addEventListener("click", () => drawer.classList.add("hidden"));

  document.getElementById("uploadForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData(e.target);
    try {
      const inc = await fetchJson("/api/triage/upload", {
        method: "POST",
        body: formData,
      });
      state.selectedId = inc.incident_id;
      drawer.classList.add("hidden");
      showToast(`Multimodal triage complete (${inc.diagnosis.model_used}) → ${inc.dispatch_action}`);
      await refreshAll();
    } catch (err) {
      showToast(`Upload failed: ${err.message}`);
    }
  });

  document.getElementById("filterPills").querySelectorAll(".filter-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll(".filter-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      state.filter = pill.dataset.filter;
      renderIncidents();
    });
  });
}

function initStream() {
  const evtSource = new EventSource("/api/stream");
  evtSource.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      if (msg.type === "incident_created" || msg.type === "incident_updated") {
        refreshAll();
      }
    } catch (_) {
      // Ignore keepalive or parse noise
    }
  };
  evtSource.onerror = () => {
    document.getElementById("sseBadge").textContent = "● RECONNECTING";
  };
  evtSource.onopen = () => {
    document.getElementById("sseBadge").textContent = "● LIVE STREAM";
  };
}

(async function boot() {
  initListeners();
  await initScenarios();
  await refreshAll();
  initStream();
})();
