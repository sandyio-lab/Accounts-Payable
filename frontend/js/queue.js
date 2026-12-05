import { listInvoices } from "./api.js";
import { DEMO_MODE, PAGE_SIZE, POLL_INTERVAL_MS } from "./config.js";
import {
  debounce,
  escapeHtml,
  formatCurrency,
  formatDateTime,
  formatRisk,
  renderReasonChips,
  statusClass
} from "./utils.js";

const tbody = document.getElementById("queue-tbody");
const banner = document.getElementById("status-banner");
const searchInput = document.getElementById("search-input");
const statusFilter = document.getElementById("status-filter");
const pageInfo = document.getElementById("page-info");
const prevBtn = document.getElementById("prev-page");
const nextBtn = document.getElementById("next-page");

const state = { page: 1, total: 0, items: [], loading: false };
let inflight = null;
let pollTimer = null;

function showBanner(message, kind = "error") {
  if (!banner) return;
  banner.innerHTML = message
    ? `<div class="${kind === "error" ? "banner--error" : "empty-doc-note"}" style="margin-bottom:16px;">${escapeHtml(message)}</div>`
    : "";
}

function syncUrl() {
  const url = new URL(window.location.href);
  const q = searchInput?.value.trim();
  const status = statusFilter?.value;
  q ? url.searchParams.set("q", q) : url.searchParams.delete("q");
  status && status !== "all" ? url.searchParams.set("status", status) : url.searchParams.delete("status");
  window.history.replaceState({}, "", url);
}

function totalPages() {
  return Math.max(1, Math.ceil(state.total / PAGE_SIZE));
}

function renderTable() {
  if (!tbody) return;

  if (!state.items.length) {
    tbody.innerHTML = `<tr><td colspan="8" style="color:var(--text-secondary);">${
      state.loading ? "Loading invoices..." : "No invoices found."
    }</td></tr>`;
  } else {
    tbody.innerHTML = state.items
      .map((c) => {
        const inv = c.invoice || {};
        const dec = c.decision || {};
        const status = statusClass(dec.status || "processing");
        const detailUrl = `detail.html?id=${encodeURIComponent(inv.invoice_id || "")}${DEMO_MODE ? "&demo=1" : ""}`;

        return `
          <tr>
            <td><a href="${detailUrl}"><strong>${escapeHtml(inv.invoice_number || inv.invoice_id)}</strong></a></td>
            <td>${escapeHtml(inv.vendor_name || "—")}</td>
            <td>${escapeHtml(inv.invoice_date || "—")}</td>
            <td><strong>${formatCurrency(inv.total, inv.currency)}</strong></td>
            <td><span class="badge badge--${status}">${escapeHtml(status)}</span></td>
            <td class="risk-score">${escapeHtml(formatRisk(dec.risk_score))}</td>
            <td>${renderReasonChips(dec.reasons)}</td>
            <td>${escapeHtml(formatDateTime(inv.received_at))}</td>
          </tr>
        `;
      })
      .join("");
  }

  const pages = totalPages();
  if (pageInfo) {
    pageInfo.textContent = state.total
      ? `Page ${state.page} of ${pages} (${state.total} total)`
      : "0 items";
  }
  if (prevBtn) prevBtn.disabled = state.loading || state.page <= 1;
  if (nextBtn) nextBtn.disabled = state.loading || state.page >= pages;
}

async function load({ silent = false } = {}) {
  inflight?.abort();
  const ctrl = new AbortController();
  inflight = ctrl;

  if (!silent) {
    state.loading = true;
    renderTable();
  }

  try {
    const res = await listInvoices(
      {
        page: state.page,
        pageSize: PAGE_SIZE,
        status: statusFilter?.value || "all",
        q: searchInput?.value || ""
      },
      ctrl.signal
    );
    if (ctrl.signal.aborted) return;

    state.items = res.items;
    state.total = res.total;

    // If the current page no longer exists (e.g. items were removed), step back.
    if (state.page > totalPages()) {
      state.page = totalPages();
      return load({ silent });
    }

    showBanner(DEMO_MODE ? "Demo mode: showing sample data, not the live backend." : "", "info");
  } catch (err) {
    if (ctrl.signal.aborted) return;
    showBanner(`Could not load invoices: ${err.message}`);
    if (!silent) {
      state.items = [];
      state.total = 0;
    }
  } finally {
    if (inflight === ctrl) {
      state.loading = false;
      renderTable();
      schedulePoll();
    }
  }
}

// Keep refreshing while any invoice on the page is still being processed.
function schedulePoll() {
  clearTimeout(pollTimer);
  const hasProcessing = state.items.some((c) => (c.decision?.status || "processing") === "processing");
  if (hasProcessing && !DEMO_MODE) {
    pollTimer = setTimeout(() => load({ silent: true }), POLL_INTERVAL_MS);
  }
}

function init() {
  const params = new URLSearchParams(window.location.search);
  if (searchInput) searchInput.value = params.get("q") || "";
  const s = params.get("status");
  if (statusFilter && s && [...statusFilter.options].some((o) => o.value === s)) {
    statusFilter.value = s;
  }
  load();
}

searchInput?.addEventListener(
  "input",
  debounce(() => {
    state.page = 1;
    syncUrl();
    load();
  }, 300)
);

statusFilter?.addEventListener("change", () => {
  state.page = 1;
  syncUrl();
  load();
});

prevBtn?.addEventListener("click", () => {
  state.page -= 1;
  load();
});

nextBtn?.addEventListener("click", () => {
  state.page += 1;
  load();
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) clearTimeout(pollTimer);
  else load({ silent: true });
});

init();
