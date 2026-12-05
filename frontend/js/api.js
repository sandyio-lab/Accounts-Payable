import { API_BASE, DEMO_MODE, ENDPOINTS, REQUEST_TIMEOUT_MS } from "./config.js";

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request(path, { method = "GET", body, signal } = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), REQUEST_TIMEOUT_MS);
  signal?.addEventListener("abort", () => ctrl.abort());

  try {
    const res = await fetch(`${API_BASE}${path}`, {
      method,
      headers: {
        Accept: "application/json",
        ...(body ? { "Content-Type": "application/json" } : {})
      },
      body: body ? JSON.stringify(body) : undefined,
      signal: ctrl.signal
    });

    if (!res.ok) {
      let detail = "";
      try {
        const err = await res.json();
        detail = err?.detail || err?.message || "";
      } catch {
        /* non-JSON error body */
      }
      throw new ApiError(detail || `HTTP ${res.status}`, res.status);
    }
    return res.status === 204 ? null : await res.json();
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err.name === "AbortError") throw new ApiError("Request timed out or was cancelled");
    throw new ApiError("Cannot reach the server");
  } finally {
    clearTimeout(timer);
  }
}

// ---------- demo-mode helpers (only used with ?demo=1) ----------
let demoCache = null;
async function loadDemo() {
  if (!demoCache) {
    const res = await fetch("./data/sample_case.json");
    if (!res.ok) throw new ApiError(`HTTP ${res.status} loading sample_case.json`, res.status);
    demoCache = await res.json();
  }
  return demoCache;
}

function normalizeCases(payload) {
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload?.items)) return payload.items;
  if (payload?.invoice && payload?.decision) return [payload];
  return [];
}

// ---------- public API ----------

/**
 * List invoices. Expected backend response:
 *   { items: [{ invoice, decision }], total, page, page_size }
 * (a bare array is also accepted, in which case paging is done client-side).
 */
export async function listInvoices({ page = 1, pageSize = 10, status = "all", q = "" } = {}, signal) {
  if (DEMO_MODE) {
    const all = normalizeCases(await loadDemo());
    const needle = q.trim().toLowerCase();
    const filtered = all.filter((c) => {
      const inv = c.invoice || {};
      const okStatus = status === "all" || c.decision?.status === status;
      const hay = [inv.invoice_id, inv.invoice_number, inv.vendor_name, inv.po_number]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return okStatus && (!needle || hay.includes(needle));
    });
    const start = (page - 1) * pageSize;
    return { items: filtered.slice(start, start + pageSize), total: filtered.length, page, page_size: pageSize };
  }

  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (status && status !== "all") params.set("status", status);
  if (q.trim()) params.set("q", q.trim());

  const data = await request(`${ENDPOINTS.invoices}?${params}`, { signal });

  if (Array.isArray(data)) {
    const start = (page - 1) * pageSize;
    return { items: data.slice(start, start + pageSize), total: data.length, page, page_size: pageSize };
  }
  return {
    items: Array.isArray(data?.items) ? data.items : [],
    total: Number(data?.total ?? data?.items?.length ?? 0),
    page: Number(data?.page ?? page),
    page_size: Number(data?.page_size ?? pageSize)
  };
}

/** Full case: { invoice, purchase_order, receipt, decision, audit } */
export async function getInvoice(id, signal) {
  if (DEMO_MODE) {
    const all = normalizeCases(await loadDemo());
    const found = all.find((c) => c.invoice?.invoice_id === id) || (id ? null : all[0]);
    if (!found) throw new ApiError(`Invoice ${id} not found`, 404);
    return found;
  }
  return request(ENDPOINTS.invoice(id), { signal });
}

export async function getMetrics(signal) {
  if (DEMO_MODE) return {};
  return request(ENDPOINTS.metrics, { signal });
}
