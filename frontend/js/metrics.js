import { getMetrics } from "./api.js";
import { DEMO_MODE } from "./config.js";
import { escapeHtml, formatPercent } from "./utils.js";

const NA = "not available";
const REASONS_NOT_AVAILABLE = "No reason-code results in the evaluation report.";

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
  const reasonsTitleEl = document.getElementById("reason-metrics-title");

  const totals = data?.totals ?? {};
  const sys = data?.system ?? {};
  const base = data?.baseline ?? {};
  const perReason = Array.isArray(data?.per_reason) ? data.per_reason : [];

  if (summaryEl) {
    summaryEl.innerHTML = `
      <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(180px, 1fr)); gap:16px;">
        ${stat("Live Invoices", num(totals.total_invoices))}
        ${stat("Live Flagged", num(totals.flagged))}
        ${stat("Benchmark False-Alarm Rate", pct(data?.false_alarm_rate))}
        ${stat("Processing Time", num(data?.timing_seconds, "s"))}
      </div>`;
  }

  if (compEl) {
    const benchmarkNote = data?.benchmark_invoice_count == null
      ? "Offline evaluation metrics, when available. Live queue totals are shown separately."
      : `Offline evaluation on ${num(data.benchmark_invoice_count)} labeled invoices; live queue totals are shown separately.`;
    compEl.innerHTML = `
      <p style="color:var(--text-secondary); font-size:0.8125rem; margin:0 0 10px;">
        ${escapeHtml(benchmarkNote)}
      </p>
      <table class="comparison-table">
        <thead><tr><th>Metric</th><th>System</th><th>Baseline</th></tr></thead>
        <tbody>
          <tr><td>Precision</td><td>${escapeHtml(pct(sys.precision))}</td><td>${escapeHtml(pct(base.precision))}</td></tr>
          <tr><td>Recall</td><td>${escapeHtml(pct(sys.recall))}</td><td>${escapeHtml(pct(base.recall))}</td></tr>
          <tr><td>False-Alarm Rate</td><td>${escapeHtml(pct(sys.false_alarm_rate ?? data?.false_alarm_rate))}</td><td>${escapeHtml(pct(base.false_alarm_rate))}</td></tr>
        </tbody>
      </table>`;
  }

  if (reasonsEl) {
    const hasRates = data?.per_reason_has_rates;
    if (reasonsTitleEl) {
      reasonsTitleEl.textContent = hasRates
        ? "Precision & Recall by Reason Code"
        : "Reason Occurrences in Benchmark";
    }
    if (!perReason.length) {
      reasonsEl.innerHTML = `<p style="color:var(--text-secondary); margin:0;">${REASONS_NOT_AVAILABLE}</p>`;
      return;
    }
    reasonsEl.innerHTML = `
      <table class="comparison-table">
        <thead>
          <tr>
            <th>Reason Code</th>
            ${hasRates ? "<th>Precision</th><th>Recall</th>" : "<th>Occurrences</th>"}
          </tr>
        </thead>
        <tbody>
          ${perReason
            .map(
              (item) => `
            <tr>
              <td><span class="chip">${escapeHtml(item.code ?? NA)}</span></td>
              ${
                hasRates
                  ? `<td>${escapeHtml(pct(item.precision))}</td><td>${escapeHtml(pct(item.recall))}</td>`
                  : `<td>${escapeHtml(num(item.count))}</td>`
              }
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
