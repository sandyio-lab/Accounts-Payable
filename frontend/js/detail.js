import { getInvoice } from "./api.js";
import { DEMO_MODE, POLL_INTERVAL_MS } from "./config.js";
import {
  REASON_LABELS,
  escapeHtml,
  formatCurrency,
  formatDateTime,
  formatRisk,
  statusClass
} from "./utils.js";

const invoiceId = new URLSearchParams(window.location.search).get("id");

let pollTimer = null;
let inflight = null;
let currentCase = null;

function showError(message) {
  const banner = document.getElementById("error-banner");
  if (!banner) return;
  banner.innerHTML = message ? `<div class="banner--error">${escapeHtml(message)}</div>` : "";
}

function renderSummary(invoice, decision) {
  const el = document.getElementById("summary-box");
  if (!el || !invoice || !decision) return;

  const status = statusClass(decision.status);
  const confidence = invoice.extraction?.confidence;

  el.innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:16px;">
      <div>
        <h1 style="margin:0 0 6px; font-size:1.5rem; letter-spacing:-0.02em;">
          ${escapeHtml(invoice.invoice_number || invoice.invoice_id)} · ${escapeHtml(invoice.vendor_name || "Unknown vendor")}
        </h1>
        <div style="color:var(--text-secondary); font-size:0.875rem;">
          ID: ${escapeHtml(invoice.invoice_id)} · PO: ${escapeHtml(invoice.po_number ?? "None")} ·
          Date: ${escapeHtml(invoice.invoice_date ?? "—")} · Due: ${escapeHtml(invoice.due_date ?? "—")}
        </div>
        <div style="color:var(--text-secondary); font-size:0.8125rem; margin-top:4px;">
          Received ${escapeHtml(formatDateTime(invoice.received_at))}
          ${invoice.source_file ? ` · ${escapeHtml(invoice.source_file)}` : ""}
          ${typeof confidence === "number" ? ` · Extraction confidence ${Math.round(confidence * 100)}%` : ""}
        </div>
      </div>
      <div style="text-align:right;">
        <div style="font-size:1.375rem; font-weight:600; font-variant-numeric:tabular-nums;">
          ${formatCurrency(invoice.total, invoice.currency)}
        </div>
        <div style="margin-top:6px; display:flex; align-items:center; justify-content:flex-end; gap:8px;">
          <span class="badge badge--${status}">${escapeHtml(status)}</span>
          <span class="risk-score" style="font-size:0.875rem;">Risk: ${escapeHtml(formatRisk(decision.risk_score))}</span>
        </div>
      </div>
    </div>
  `;
}

function renderReasons(reasons, status) {
  const el = document.getElementById("reasons-list");
  if (!el) return;

  if (status === "processing") {
    el.innerHTML = `<p style="color:var(--text-secondary); margin:0;">Checks are still running...</p>`;
    return;
  }
  if (!reasons.length) {
    el.innerHTML = `<p style="color:var(--text-secondary); margin:0;">No issues flagged.</p>`;
    return;
  }

  el.innerHTML = reasons
    .map((r) => {
      const label = REASON_LABELS[r.code] || r.code || "Flag";
      const sevClass = r.severity === "high" ? "chip--high" : "";
      return `
        <div style="display:flex; align-items:center; gap:8px; margin-bottom:8px; flex-wrap:wrap;">
          <span class="chip ${sevClass}">${escapeHtml(label)}</span>
          <span>${escapeHtml(r.detail || "")}</span>
        </div>
      `;
    })
    .join("");
}

function renderThreeColumnComparison(invoice, po, receipt, reasons) {
  const section = document.getElementById("comparison-section");
  const container = document.getElementById("comparison-container");
  if (!section || !container) return;

  const isUnreadable =
    invoice?.extraction === null ||
    reasons.some((r) => r.code === "UNREADABLE") ||
    (!Array.isArray(invoice?.lines) && !po && !receipt);

  if (isUnreadable) {
    section.style.display = "none";
    showError("This invoice file could not be read automatically. Check the flag details above.");
    return;
  }
  section.style.display = "block";

  const cur = invoice?.currency;
  const poNotice = !po
    ? `<div class="empty-doc-note" style="margin-bottom:12px;">No purchase order found</div>`
    : "";
  const receiptNotice = !receipt
    ? `<div class="empty-doc-note" style="margin-bottom:12px;">No receipt found</div>`
    : "";

  const invBySku = new Map((invoice?.lines ?? []).map((l) => [l.sku, l]));
  const poBySku = new Map((po?.lines ?? []).map((l) => [l.sku, l]));
  const rcptBySku = new Map((receipt?.lines ?? []).map((l) => [l.sku, l]));

  const skus = Array.from(new Set([...invBySku.keys(), ...poBySku.keys(), ...rcptBySku.keys()]));
  const flaggedSkus = new Set(reasons.map((r) => r.evidence?.sku).filter(Boolean));

  const rowsHtml = skus
    .map((sku) => {
      const invLine = invBySku.get(sku);
      const poLine = poBySku.get(sku);
      const rcptLine = rcptBySku.get(sku);

      const invQty = invLine ? invLine.qty : "—";
      const poQty = poLine ? poLine.qty : "—";
      const rcptQty = rcptLine ? rcptLine.qty_received : "—";

      const hasMismatch =
        flaggedSkus.has(sku) ||
        (invLine && poLine && (invLine.qty !== poLine.qty || invLine.unit_price !== poLine.unit_price)) ||
        (invLine && rcptLine && invLine.qty !== rcptLine.qty_received);

      const mismatchCls = hasMismatch ? "cell--mismatch" : "";

      return `
        <tr>
          <td><strong>${escapeHtml(sku)}</strong></td>
          <td class="${mismatchCls}">
            <div>${escapeHtml(invLine?.description ?? poLine?.description ?? "")}</div>
            <div>Qty: <strong>${escapeHtml(String(invQty))}</strong> · Unit: ${invLine ? formatCurrency(invLine.unit_price, cur) : "—"}</div>
          </td>
          <td>
            ${
              po
                ? `<div>Qty: <strong>${escapeHtml(String(poQty))}</strong> · Unit: ${poLine ? formatCurrency(poLine.unit_price, cur) : "—"}</div>`
                : `<span style="color:var(--text-secondary);">No purchase order found</span>`
            }
          </td>
          <td class="${mismatchCls}">
            ${
              receipt
                ? `<div>Received Qty: <strong>${escapeHtml(String(rcptQty))}</strong></div>`
                : `<span style="color:var(--text-secondary);">No receipt found</span>`
            }
          </td>
        </tr>
      `;
    })
    .join("");

  container.innerHTML = `
    ${poNotice}
    ${receiptNotice}
    <table class="comparison-table">
      <thead>
        <tr>
          <th>SKU</th>
          <th>Invoice (${escapeHtml(invoice?.invoice_number ?? "")})</th>
          <th>Purchase Order (${escapeHtml(po?.po_number ?? "No purchase order found")})</th>
          <th>Receipt (${escapeHtml(receipt?.receipt_id ?? "No receipt found")})</th>
        </tr>
      </thead>
      <tbody>
        ${rowsHtml || `<tr><td colspan="4">No line items available.</td></tr>`}
      </tbody>
    </table>
  `;
}

function renderDetail(data) {
  currentCase = data;
  const { invoice, purchase_order, receipt, decision } = data;
  const reasons = decision?.reasons ?? [];

  showError("");
  renderSummary(invoice, decision);
  renderReasons(reasons, decision?.status);
  renderThreeColumnComparison(invoice, purchase_order, receipt, reasons);

  const actionsEl = document.getElementById("decision-actions");
  if (actionsEl) {
    actionsEl.style.display = decision?.status === "flagged" ? "block" : "none";
  }

  // Hand the full case to the approve/reject and audit-log modules.
  // They can listen with: document.addEventListener("case:loaded", e => e.detail)
  document.dispatchEvent(new CustomEvent("case:loaded", { detail: data }));

  clearTimeout(pollTimer);
  if (decision?.status === "processing" && !DEMO_MODE) {
    pollTimer = setTimeout(loadCase, POLL_INTERVAL_MS);
  }
}

document.addEventListener("case:vendor-added", (event) => {
  if (!currentCase) return;
  const { vendor_id, vendor_name, audit } = event.detail;
  currentCase.invoice.vendor_id = vendor_id;
  currentCase.invoice.vendor_name = vendor_name;
  if (audit) currentCase.audit.push(audit);
  renderSummary(currentCase.invoice, currentCase.decision);
  document.dispatchEvent(new CustomEvent("case:loaded", { detail: currentCase }));
});

async function loadCase() {
  if (!invoiceId && !DEMO_MODE) {
    showError("No invoice selected. Open an invoice from the queue.");
    const box = document.getElementById("summary-box");
    if (box) box.innerHTML = "";
    document.getElementById("comparison-section")?.style.setProperty("display", "none");
    return;
  }

  inflight?.abort();
  const ctrl = new AbortController();
  inflight = ctrl;

  try {
    const data = await getInvoice(invoiceId, ctrl.signal);
    if (ctrl.signal.aborted) return;
    renderDetail(data);
  } catch (err) {
    if (ctrl.signal.aborted) return;
    showError(
      err.status === 404
        ? `Invoice ${invoiceId} was not found.`
        : `Could not load invoice detail: ${err.message}`
    );
    // Keep trying on transient failures if we were already polling.
    if (!err.status || err.status >= 500) {
      clearTimeout(pollTimer);
      pollTimer = setTimeout(loadCase, POLL_INTERVAL_MS * 2);
    }
  }
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden) clearTimeout(pollTimer);
  else loadCase();
});

loadCase();
