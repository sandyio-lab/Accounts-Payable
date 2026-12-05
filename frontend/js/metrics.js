import { getMetrics } from "./api.js";
import { DEMO_MODE } from "./config.js";
import { escapeHtml, formatPercent } from "./utils.js";

const NA = "not run yet";

function num(val, suffix = "") {
  if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) return NA;
  return `${val}${suffix}`;
}

function pct(val) {
  const out = formatPercent(val);
  return out === "—" ? NA : out;
}

function stat(label, value) {
  return `
    <div>
      <div style="color:var(--text-secondary); font-size:0.75rem; text-transform:uppercase;">${escapeHtml(label)}</div>
      <div style="font-size:1.25rem; font-weight:600;">${escapeHtml(value)}</div>
    </div>`;
}

function renderMetrics(data) {
  const summaryEl = document.getElementById("metrics-summary");
  const compEl = document.getElementById("comparison-metrics");
  const reasonsEl = document.getElementById("reason-metrics");

  const totals = data?.totals ?? {};
  const sys = data?.system ?? {};
  const base = data?.baseline ?? {};
  const perReason = Array.isArray(data?.per_reason) ? data.per_reason : [];

  if (summaryEl) {
    summaryEl.innerHTML = `
      <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(180px, 1fr)); gap:16px;">
        ${stat("Total Invoices", num(totals.total_invoices))}
        ${stat("Flagged", num(totals.flagged))}
        ${stat("False-Alarm Rate", pct(data?.false_alarm_rate))}
        ${stat("Avg Processing Time", num(data?.timing_seconds, "s"))}
      </div>`;
  }

  if (compEl) {
    compEl.innerHTML = `
      <table class="comparison-table">
        <thead><tr><th>Metric</th><th>System</th><th>Baseline</th></tr></thead>
        <tbody>
          <tr><td>Precision</td><td>${escapeHtml(pct(sys.precision))}</td><td>${escapeHtml(pct(base.precision))}</td></tr>
          <tr><td>Recall</td><td>${escapeHtml(pct(sys.recall))}</td><td>${escapeHtml(pct(base.recall))}</td></tr>
          <tr><td>Minutes per Invoice</td><td>${escapeHtml(num(sys.minutes_per_invoice))}</td><td>${escapeHtml(num(base.manual_minutes_per_invoice))}</td></tr>
        </tbody>
      </table>`;
  }

  if (reasonsEl) {
    if (!perReason.length) {
      reasonsEl.innerHTML = `<p style="color:var(--text-secondary); margin:0;">not run yet</p>`;
      return;
    }
    reasonsEl.innerHTML = `
      <table class="comparison-table">
        <thead><tr><th>Reason Code</th><th>Precision</th><th>Recall</th></tr></thead>
        <tbody>
          ${perReason
            .map(
              (item) => `
            <tr>
              <td><span class="chip">${escapeHtml(item.code ?? NA)}</span></td>
              <td>${escapeHtml(pct(item.precision))}</td>
              <td>${escapeHtml(pct(item.recall))}</td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  }
}

async function initMetrics() {
  const banner = document.getElementById("metrics-banner");
  try {
    const data = await getMetrics();
    if (banner) {
      banner.innerHTML = DEMO_MODE
        ? `<div class="empty-doc-note" style="margin-bottom:16px;">Demo mode: no live metrics.</div>`
        : "";
    }
    renderMetrics(data);
  } catch (err) {
    if (banner) {
      banner.innerHTML = `<div class="banner--error">Could not load metrics: ${escapeHtml(err.message)}</div>`;
    }
    renderMetrics({});
  }
}

initMetrics();
