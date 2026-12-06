import { API_BASE, DEMO_MODE, ENDPOINTS, REQUEST_TIMEOUT_MS } from "./config.js";

export class ApiError extends Error {
  constructor(message, status = 0, code = "") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

function parseErrorBody(err) {
  if (!err) return { message: "", code: "" };
  if (typeof err.detail === "object" && err.detail !== null) {
    return { message: err.detail.message || "", code: err.detail.code || "" };
  }
  return { message: err.detail || err.message || "", code: err.code || "" };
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
      let parsed = { message: "", code: "" };
      try {
        parsed = parseErrorBody(await res.json());
      } catch {}
      throw new ApiError(parsed.message || `HTTP ${res.status}`, res.status, parsed.code);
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

function normalizeQueueItem(item) {
  if (item?.invoice && item?.decision) return item;
  return {
    invoice: {
      invoice_id: item.invoice_id,
      vendor_id: item.vendor_id,
      vendor_name: item.vendor_name,
      invoice_number: item.invoice_number,
      invoice_date: item.invoice_date,
      currency: item.currency,
      total: item.total,
      received_at: item.created_at
    },
    decision: {
      invoice_id: item.invoice_id,
      status: item.status,
      risk_score: item.risk_score,
      reasons: item.reasons || []
    }
  };
}

export async function listInvoices({ page = 1, pageSize = 10, status = "all", q = "" } = {}, signal) {
  const offset = (page - 1) * pageSize;
  const params = new URLSearchParams({
    limit: String(pageSize),
    offset: String(offset)
  });
  if (status && status !== "all") params.set("status", status);
  if (q.trim()) params.set("search", q.trim());

  const data = await request(`${ENDPOINTS.invoices}?${params}`, { signal });
  const rawItems = Array.isArray(data?.items) ? data.items : [];
  return {
    items: rawItems.map(normalizeQueueItem),
    total: Number(data?.total ?? rawItems.length),
    page,
    page_size: pageSize
  };
}

export async function getInvoice(id, signal) {
  return request(ENDPOINTS.invoice(id), { signal });
}

export async function getMetrics(signal) {
  const data = await request(ENDPOINTS.metrics, { signal });
  const byStatus = data?.by_status ?? {};
  const ev = data?.evaluation ?? {};
  const system = ev.rules_engine ?? ev.system ?? {};
  const baseline = ev.plain_rules_baseline ?? ev.baseline ?? {};
  const perReason = Array.isArray(ev.per_reason)
    ? ev.per_reason
    : Array.isArray(ev.detection)
      ? ev.detection
      : Object.entries(ev.reason_counts ?? {}).map(([code, count]) => ({ code, count }));

  return {
    totals: {
      total_invoices: data?.total_invoices ?? 0,
      flagged: byStatus.flagged ?? 0
    },
    benchmark_invoice_count: ev.invoice_count ?? ev.totals?.invoices ?? null,
    false_alarm_rate: ev.false_alarm_rate ?? system.false_alarm_rate ?? null,
    timing_seconds:
      ev.timing_seconds ?? ev.timing?.system_seconds_per_invoice ?? null,
    system,
    baseline,
    per_reason: perReason,
    per_reason_has_rates:
      Array.isArray(ev.per_reason) || Array.isArray(ev.detection)
  };
}

export function uploadInvoice(file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}${ENDPOINTS.upload}`);
    xhr.setRequestHeader("Accept", "application/json");
    xhr.timeout = REQUEST_TIMEOUT_MS;

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) {
        onProgress(Math.round((e.loaded / e.total) * 100));
      }
    };

    xhr.onload = () => {
      let data = {};
      try { data = JSON.parse(xhr.responseText || "{}"); } catch {}
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(data);
      } else {
        const parsed = parseErrorBody(data);
        reject(new ApiError(parsed.message || `HTTP ${xhr.status}`, xhr.status, parsed.code));
      }
    };

    xhr.onerror = () => reject(new ApiError("Cannot reach the server"));
    xhr.ontimeout = () => reject(new ApiError("Upload timed out"));

    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}

export async function submitDecision(id, { action, reviewer, comment = "" }, signal) {
  return request(ENDPOINTS.decision(id), {
    method: "POST",
    body: {
      status: action,
      actor: reviewer,
      comment: comment || null
    },
    signal
  });
}

export async function addInvoiceVendor(id, actor, signal) {
  return request(`/api/invoices/${encodeURIComponent(id)}/vendor`, {
    method: "POST",
    body: { actor },
    signal
  });
}
